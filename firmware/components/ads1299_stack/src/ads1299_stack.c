/**
 * @file ads1299_stack.c
 * @brief Hardware-independent 1..8 layer (8..64 channel) ADS1299 Lego-stack driver.
 */
#include "ads1299_stack.h"

#include <string.h>

static uint8_t sr_to_config1_dr(cheapbci_sample_rate_t sr) {
    switch (sr) {
        case CHEAPBCI_SR_250:  return ADS_DR_250SPS;
        case CHEAPBCI_SR_500:  return ADS_DR_500SPS;
        case CHEAPBCI_SR_1000: return ADS_DR_1000SPS;
        case CHEAPBCI_SR_2000: return ADS_DR_2000SPS;
        default:               return ADS_DR_250SPS;
    }
}

uint16_t cheapbci_sample_rate_hz(cheapbci_sample_rate_t sr) {
    switch (sr) {
        case CHEAPBCI_SR_250:  return 250;
        case CHEAPBCI_SR_500:  return 500;
        case CHEAPBCI_SR_1000: return 1000;
        case CHEAPBCI_SR_2000: return 2000;
        default:               return 250;
    }
}

static double gain_code_to_factor(uint8_t gain_code) {
    switch (gain_code & 0x70) {
        case ADS_GAIN_1:  return 1.0;
        case ADS_GAIN_2:  return 2.0;
        case ADS_GAIN_4:  return 4.0;
        case ADS_GAIN_6:  return 6.0;
        case ADS_GAIN_8:  return 8.0;
        case ADS_GAIN_12: return 12.0;
        case ADS_GAIN_24: return 24.0;
        default:          return 24.0;
    }
}

int32_t ads1299_decode_i24_be(const uint8_t b[3]) {
    uint32_t raw = ((uint32_t)b[0] << 16) | ((uint32_t)b[1] << 8) | (uint32_t)b[2];
    if (raw & 0x00800000u) {
        raw |= 0xFF000000u; /* Sign-extend 24-bit two's complement to 32-bit */
    }
    return (int32_t)raw;
}

double ads1299_counts_to_uv(int32_t counts, uint8_t gain_code) {
    double g = gain_code_to_factor(gain_code);
    /* Full-scale = +/- VREF / Gain = +/- 4.5 V / Gain across 2^23 - 1 counts */
    return ((double)counts * CHEAPBCI_ADS_VREF_UV) / (g * 8388607.0);
}

int ads1299_write_cmd(ads1299_stack_t *stk, uint8_t cs_slot, uint8_t cmd) {
    if (!stk || cs_slot >= CHEAPBCI_MAX_LAYERS) return -1;
    uint8_t rx = 0;
    stk->hal.cs_set(stk->hal.ctx, cs_slot, true);
    int rc = stk->hal.spi_transfer(stk->hal.ctx, &cmd, &rx, 1);
    stk->hal.delay_us(stk->hal.ctx, 3); /* >= 4 t_CLK (~2 us) before CS high per SBAS499C */
    stk->hal.cs_set(stk->hal.ctx, cs_slot, false);
    stk->hal.delay_us(stk->hal.ctx, 2);
    return rc;
}

int ads1299_read_reg(ads1299_stack_t *stk, uint8_t cs_slot, uint8_t reg, uint8_t *val) {
    if (!stk || !val || cs_slot >= CHEAPBCI_MAX_LAYERS || reg >= ADS_NUM_REGS) return -1;
    uint8_t tx[3] = { (uint8_t)(ADS_CMD_RREG | (reg & 0x1F)), 0x00, 0x00 };
    uint8_t rx[3] = { 0, 0, 0 };
    stk->hal.cs_set(stk->hal.ctx, cs_slot, true);
    int rc = stk->hal.spi_transfer(stk->hal.ctx, tx, rx, 3);
    stk->hal.delay_us(stk->hal.ctx, 3);
    stk->hal.cs_set(stk->hal.ctx, cs_slot, false);
    stk->hal.delay_us(stk->hal.ctx, 2);
    if (rc == 0) *val = rx[2];
    return rc;
}

int ads1299_write_reg(ads1299_stack_t *stk, uint8_t cs_slot, uint8_t reg, uint8_t val) {
    if (!stk || cs_slot >= CHEAPBCI_MAX_LAYERS || reg >= ADS_NUM_REGS) return -1;
    uint8_t tx[3] = { (uint8_t)(ADS_CMD_WREG | (reg & 0x1F)), 0x00, val };
    uint8_t rx[3] = { 0, 0, 0 };
    stk->hal.cs_set(stk->hal.ctx, cs_slot, true);
    int rc = stk->hal.spi_transfer(stk->hal.ctx, tx, rx, 3);
    stk->hal.delay_us(stk->hal.ctx, 3);
    stk->hal.cs_set(stk->hal.ctx, cs_slot, false);
    stk->hal.delay_us(stk->hal.ctx, 2);
    return rc;
}

int ads1299_stack_init(ads1299_stack_t *stk, const cheapbci_hal_t *hal) {
    if (!stk || !hal || !hal->cs_set || !hal->reset_set || !hal->start_set ||
        !hal->delay_us || !hal->spi_transfer) {
        return -1;
    }

    memset(stk, 0, sizeof(*stk));
    stk->hal = *hal;
    stk->sample_rate = CHEAPBCI_SR_250;
    stk->gain_code = ADS_GAIN_24;
    stk->input_mux = ADS_MUX_NORMAL;
    stk->srb1_enabled = true;

    /* Deassert all CS0..CS7 and STOP conversions */
    stk->hal.start_set(stk->hal.ctx, false);
    for (uint8_t s = 0; s < CHEAPBCI_MAX_LAYERS; s++) {
        stk->hal.cs_set(stk->hal.ctx, s, false);
    }

    /* Hardware global RESET pulse (> 2 t_CLK) + 18 t_CLK + oscillator settle */
    stk->hal.reset_set(stk->hal.ctx, true);
    stk->hal.delay_us(stk->hal.ctx, 100);
    stk->hal.reset_set(stk->hal.ctx, false);
    stk->hal.delay_us(stk->hal.ctx, 20000); /* 20 ms VCAP1 / power-on settle */

    /* Auto-probe all 8 hardware CS pin-shift slots (CS0..CS7) */
    stk->num_layers = 0;
    for (uint8_t slot = 0; slot < CHEAPBCI_MAX_LAYERS; slot++) {
        /* ADS1299 wakes up in RDATAC mode — send SDATAC before reading registers! */
        if (ads1299_write_cmd(stk, slot, ADS_CMD_SDATAC) != 0) {
            return -2;
        }
        uint8_t id = 0xFF;
        if (ads1299_read_reg(stk, slot, ADS_REG_ID, &id) != 0) {
            return -3;
        }
        stk->layer_ids[slot] = id;
        /* Valid ADS1299-8 responds with (id & 0x1F) == 0x1E (typically 0x3E); empty slot reads 0x00 or 0xFF */
        if (id != 0x00 && id != 0xFF && ((id & ADS_ID_MASK_8CH) == ADS_ID_VAL_8CH)) {
            stk->layer_present[slot] = true;
            stk->slot_to_cs[stk->num_layers] = slot;
            stk->num_layers++;
        } else {
            /* In Lego vertical stack, upper slots are contiguous; stop cleanly if empty */
            stk->layer_present[slot] = false;
        }
    }

    if (stk->num_layers == 0) {
        return -4; /* No cheapBCI-AFE8 boards detected on stacking bus */
    }
    return (int)stk->num_layers;
}

int ads1299_stack_configure(ads1299_stack_t *stk,
                            cheapbci_sample_rate_t sr,
                            uint8_t gain_code,
                            uint8_t input_mux,
                            bool srb1_enable) {
    if (!stk || stk->num_layers == 0) return -1;

    /* Ensure stopped before register writes */
    stk->hal.start_set(stk->hal.ctx, false);
    stk->streaming = false;

    uint8_t cfg1 = (uint8_t)(ADS_CONFIG1_BASE | sr_to_config1_dr(sr));
    uint8_t cfg2 = (input_mux == ADS_MUX_TEST_SIG) ? ADS_CONFIG2_TEST : ADS_CONFIG2_NORMAL;
    uint8_t ch_val = (uint8_t)((gain_code & 0x70) | (input_mux & 0x07));
    uint8_t misc1 = srb1_enable ? ADS_MISC1_SRB1_ON : ADS_MISC1_SRB1_OFF;

    for (uint8_t i = 0; i < stk->num_layers; i++) {
        uint8_t slot = stk->slot_to_cs[i];
        /* CRITICAL: ONLY Layer 0 (bottom-most AFE8) enables PD_BIAS=1 (RLD Master)!
         * Layers 1..7 MUST keep PD_BIAS=0 so their BIAS_OUT pins do NOT fight over shared BIAS_OUT bus! */
        uint8_t cfg3 = (i == 0) ? ADS_CONFIG3_RLD_MASTER : ADS_CONFIG3_RLD_SLAVE;

        if (ads1299_write_cmd(stk, slot, ADS_CMD_SDATAC) != 0) return -2;
        if (ads1299_write_reg(stk, slot, ADS_REG_CONFIG3, cfg3) != 0) return -3;
        if (ads1299_write_reg(stk, slot, ADS_REG_CONFIG1, cfg1) != 0) return -4;
        if (ads1299_write_reg(stk, slot, ADS_REG_CONFIG2, cfg2) != 0) return -5;
        if (ads1299_write_reg(stk, slot, ADS_REG_LOFF, ADS_LOFF_OFF) != 0) return -6;
        if (ads1299_write_reg(stk, slot, ADS_REG_MISC1, misc1) != 0) return -7;

        /* Enable BIAS sensing on all active normal channels (contributes into shared BIAS_INV!) */
        uint8_t bias_mask = (input_mux == ADS_MUX_NORMAL) ? 0xFF : 0x00;
        if (ads1299_write_reg(stk, slot, ADS_REG_BIAS_SENSP, bias_mask) != 0) return -8;
        if (ads1299_write_reg(stk, slot, ADS_REG_BIAS_SENSN, 0x00) != 0) return -9;
        if (ads1299_write_reg(stk, slot, ADS_REG_LOFF_SENSP, 0x00) != 0) return -10;
        if (ads1299_write_reg(stk, slot, ADS_REG_LOFF_SENSN, 0x00) != 0) return -11;

        for (uint8_t ch = 0; ch < CHEAPBCI_CH_PER_LAYER; ch++) {
            if (ads1299_write_reg(stk, slot, (uint8_t)(ADS_REG_CH1SET + ch), ch_val) != 0) {
                return -12;
            }
        }

        /* Readback verification on CONFIG1 & CONFIG3 */
        uint8_t rb1 = 0, rb3 = 0;
        if (ads1299_read_reg(stk, slot, ADS_REG_CONFIG1, &rb1) != 0 || rb1 != cfg1) return -13;
        if (ads1299_read_reg(stk, slot, ADS_REG_CONFIG3, &rb3) != 0 || (rb3 & 0xFE) != (cfg3 & 0xFE)) return -14;
    }

    /* Wait for internal reference buffer & VCAP1 stabilization */
    stk->hal.delay_us(stk->hal.ctx, 10000);

    stk->sample_rate = sr;
    stk->gain_code = gain_code;
    stk->input_mux = input_mux;
    stk->srb1_enabled = srb1_enable;
    return 0;
}

int ads1299_stack_start(ads1299_stack_t *stk) {
    if (!stk || stk->num_layers == 0) return -1;
    /* Hardware START pin is shared across all 1..8 layers via U7 buffer:
     * a single rising edge synchronizes EVERY ADS1299 modulator to +/- 1 ns! */
    stk->hal.start_set(stk->hal.ctx, true);
    stk->streaming = true;
    return 0;
}

int ads1299_stack_stop(ads1299_stack_t *stk) {
    if (!stk) return -1;
    stk->hal.start_set(stk->hal.ctx, false);
    stk->streaming = false;
    return 0;
}

int ads1299_stack_read_frame(ads1299_stack_t *stk,
                             uint32_t timestamp_us,
                             uint16_t vbat_mv,
                             cheapbci_frame_t *out) {
    if (!stk || !out || stk->num_layers == 0) return -1;

    memset(out, 0, sizeof(*out));
    out->timestamp_us = timestamp_us;
    out->num_layers = stk->num_layers;
    out->sample_rate_code = (uint8_t)stk->sample_rate;
    out->vbat_mv = vbat_mv;

    /* Command byte + 27 data bytes via RDATA (safe & deterministic across 1..8 multiplexed CS lines!) */
    uint8_t tx[1 + ADS_RAW_FRAME_BYTES];
    uint8_t rx[1 + ADS_RAW_FRAME_BYTES];
    memset(tx, 0, sizeof(tx));
    tx[0] = ADS_CMD_RDATA;

    for (uint8_t i = 0; i < stk->num_layers; i++) {
        uint8_t slot = stk->slot_to_cs[i];
        memset(rx, 0, sizeof(rx));
        stk->hal.cs_set(stk->hal.ctx, slot, true);
        int rc = stk->hal.spi_transfer(stk->hal.ctx, tx, rx, sizeof(tx));
        stk->hal.cs_set(stk->hal.ctx, slot, false);
        if (rc != 0) return -2;

        /* Validate ADS1299 24-bit status header top nibble == 0b1100 (0xC0) */
        const uint8_t *raw = &rx[1];
        if ((raw[0] & 0xF0) != 0xC0) {
            return -3; /* Corrupted SPI frame / bus framing fault */
        }

        uint8_t loff_p = (uint8_t)(((raw[0] & 0x0F) << 4) | ((raw[1] >> 4) & 0x0F));
        uint8_t loff_n = (uint8_t)(((raw[1] & 0x0F) << 4) | ((raw[2] >> 4) & 0x0F));
        out->loff_statp_mask |= ((uint64_t)loff_p) << (i * 8u);
        out->loff_statn_mask |= ((uint64_t)loff_n) << (i * 8u);

        for (uint8_t ch = 0; ch < CHEAPBCI_CH_PER_LAYER; ch++) {
            out->samples[i * CHEAPBCI_CH_PER_LAYER + ch] = ads1299_decode_i24_be(&raw[3 + ch * 3]);
        }
    }

    if (out->loff_statp_mask != 0 || out->loff_statn_mask != 0) {
        out->status_flags |= (1u << 3); /* CHEAPBCI_FLAG_LEAD_OFF_ANY */
    }
    if (vbat_mv > 0 && vbat_mv < 3450) {
        out->status_flags |= (1u << 2); /* CHEAPBCI_FLAG_LOW_BAT */
    }
    if (stk->input_mux == ADS_MUX_TEST_SIG) {
        out->status_flags |= (1u << 1); /* CHEAPBCI_FLAG_TEST_SIG */
    }
    return 0;
}

int ads1299_stack_set_impedance_test(ads1299_stack_t *stk, uint8_t channel_idx, bool enable) {
    if (!stk || stk->num_layers == 0) return -1;
    uint8_t total_ch = (uint8_t)(stk->num_layers * CHEAPBCI_CH_PER_LAYER);
    if (channel_idx >= total_ch) return -2;

    uint8_t layer_i = (uint8_t)(channel_idx / CHEAPBCI_CH_PER_LAYER);
    uint8_t ch_bit  = (uint8_t)(1u << (channel_idx % CHEAPBCI_CH_PER_LAYER));
    uint8_t slot    = stk->slot_to_cs[layer_i];

    uint8_t cur_sensp = 0;
    if (ads1299_read_reg(stk, slot, ADS_REG_LOFF_SENSP, &cur_sensp) != 0) return -3;
    uint8_t next_sensp = enable ? (uint8_t)(cur_sensp | ch_bit) : (uint8_t)(cur_sensp & (uint8_t)(~ch_bit));

    if (ads1299_write_reg(stk, slot, ADS_REG_LOFF, next_sensp ? ADS_LOFF_AC_6NA : ADS_LOFF_OFF) != 0) return -4;
    if (ads1299_write_reg(stk, slot, ADS_REG_LOFF_SENSP, next_sensp) != 0) return -5;
    if (ads1299_write_reg(stk, slot, ADS_REG_CONFIG4, next_sensp ? 0x02 : 0x00) != 0) return -6;
    return 0;
}
