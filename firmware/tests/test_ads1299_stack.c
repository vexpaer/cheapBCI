/**
 * @file test_ads1299_stack.c
 * @brief Host-compiled C unit test & 8-Layer Virtual ADS1299 Hardware Bus Simulator.
 *
 * Simulates the exact cheapBCI PCB hardware:
 *   - 1..8 stacked identical ADS1299-8 chips addressed via hardware CS0..CS7 pin-shift bus
 *   - Authentic ADS1299 register banks, RDATAC/SDATAC/RREG/WREG/RDATA SPI state machine
 *   - Deterministic microvolt EEG sine/edge-case waveforms across all 64 channels
 *   - Cross-language binary golden-vector export for Python receiver verification
 */
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ads1299_stack.h"
#include "cheapbci_protocol.h"

/* ---------------- Virtual 8-Layer ADS1299 Hardware Bus Emulator ---------------- */
typedef struct {
    uint8_t regs[ADS_NUM_REGS];
    bool    rdatac_mode;
    int32_t next_samples[CHEAPBCI_CH_PER_LAYER];
    uint8_t loff_p_fault;
    uint8_t loff_n_fault;
} virtual_ads1299_t;

typedef struct {
    uint8_t installed_layers;
    bool    cs_active[CHEAPBCI_MAX_LAYERS];
    bool    reset_asserted;
    bool    start_high;
    uint32_t total_delay_us;
    virtual_ads1299_t chips[CHEAPBCI_MAX_LAYERS];
} virtual_bus_t;

static void vbus_reset_chips(virtual_bus_t *bus) {
    for (uint8_t i = 0; i < bus->installed_layers; i++) {
        memset(bus->chips[i].regs, 0, sizeof(bus->chips[i].regs));
        bus->chips[i].regs[ADS_REG_ID]      = ADS_ID_TYPICAL_8CH; /* 0x3E */
        bus->chips[i].regs[ADS_REG_CONFIG1] = 0x96;
        bus->chips[i].regs[ADS_REG_CONFIG2] = 0xC0;
        bus->chips[i].regs[ADS_REG_CONFIG3] = 0x60;
        bus->chips[i].rdatac_mode = true; /* ADS1299 resets into RDATAC mode */
    }
}

static void vbus_init(virtual_bus_t *bus, uint8_t n_layers) {
    memset(bus, 0, sizeof(*bus));
    bus->installed_layers = n_layers;
    vbus_reset_chips(bus);
}

static void vhal_cs_set(void *ctx, uint8_t layer, bool asserted) {
    virtual_bus_t *bus = (virtual_bus_t *)ctx;
    assert(layer < CHEAPBCI_MAX_LAYERS);
    bus->cs_active[layer] = asserted;
    /* Hardware bus safety: assert at most ONE CS line is active at any instant! */
    int active_cnt = 0;
    for (int i = 0; i < CHEAPBCI_MAX_LAYERS; i++) {
        if (bus->cs_active[i]) active_cnt++;
    }
    assert(active_cnt <= 1);
}

static void vhal_reset_set(void *ctx, bool asserted) {
    virtual_bus_t *bus = (virtual_bus_t *)ctx;
    if (asserted && !bus->reset_asserted) {
        vbus_reset_chips(bus);
    }
    bus->reset_asserted = asserted;
}

static void vhal_start_set(void *ctx, bool high) {
    virtual_bus_t *bus = (virtual_bus_t *)ctx;
    bus->start_high = high;
}

static void vhal_delay_us(void *ctx, uint32_t us) {
    virtual_bus_t *bus = (virtual_bus_t *)ctx;
    bus->total_delay_us += us;
}

static int vhal_spi_transfer(void *ctx, const uint8_t *tx, uint8_t *rx, size_t len) {
    virtual_bus_t *bus = (virtual_bus_t *)ctx;
    int sel = -1;
    for (int i = 0; i < CHEAPBCI_MAX_LAYERS; i++) {
        if (bus->cs_active[i]) {
            assert(sel == -1);
            sel = i;
        }
    }
    if (sel < 0 || sel >= (int)bus->installed_layers) {
        /* Empty slot -> floating/pulled MISO returns 0xFF */
        memset(rx, 0xFF, len);
        return 0;
    }

    virtual_ads1299_t *chip = &bus->chips[sel];
    memset(rx, 0x00, len);
    if (len == 0) return 0;

    uint8_t cmd = tx[0];
    if (cmd == ADS_CMD_SDATAC) {
        chip->rdatac_mode = false;
    } else if (cmd == ADS_CMD_RDATAC) {
        chip->rdatac_mode = true;
    } else if ((cmd & 0xE0) == ADS_CMD_RREG && len >= 3) {
        assert(!chip->rdatac_mode); /* Datasheet rule: SDATAC required before RREG! */
        uint8_t addr = cmd & 0x1F;
        uint8_t cnt  = (uint8_t)(tx[1] + 1u);
        for (uint8_t k = 0; k < cnt && (size_t)(2 + k) < len; k++) {
            rx[2 + k] = (addr + k < ADS_NUM_REGS) ? chip->regs[addr + k] : 0;
        }
    } else if ((cmd & 0xE0) == ADS_CMD_WREG && len >= 3) {
        assert(!chip->rdatac_mode); /* Datasheet rule: SDATAC required before WREG! */
        uint8_t addr = cmd & 0x1F;
        uint8_t cnt  = (uint8_t)(tx[1] + 1u);
        for (uint8_t k = 0; k < cnt && (size_t)(2 + k) < len; k++) {
            if (addr + k != ADS_REG_ID && addr + k < ADS_NUM_REGS) {
                chip->regs[addr + k] = tx[2 + k];
            }
        }
    } else if (cmd == ADS_CMD_RDATA && len == 1 + ADS_RAW_FRAME_BYTES) {
        assert(bus->start_high); /* Conversions must be running */
        uint8_t lp = chip->loff_p_fault;
        uint8_t ln = chip->loff_n_fault;
        rx[1] = (uint8_t)(0xC0u | ((lp >> 4) & 0x0Fu));
        rx[2] = (uint8_t)(((lp & 0x0Fu) << 4) | ((ln >> 4) & 0x0Fu));
        rx[3] = (uint8_t)((ln & 0x0Fu) << 4);
        for (uint8_t ch = 0; ch < CHEAPBCI_CH_PER_LAYER; ch++) {
            uint32_t u = (uint32_t)chip->next_samples[ch] & 0x00FFFFFFu;
            rx[4 + ch * 3 + 0] = (uint8_t)((u >> 16) & 0xFFu);
            rx[4 + ch * 3 + 1] = (uint8_t)((u >> 8) & 0xFFu);
            rx[4 + ch * 3 + 2] = (uint8_t)(u & 0xFFu);
        }
    }
    return 0;
}

static cheapbci_hal_t make_vhal(virtual_bus_t *bus) {
    cheapbci_hal_t h = {
        .ctx = bus,
        .cs_set = vhal_cs_set,
        .reset_set = vhal_reset_set,
        .start_set = vhal_start_set,
        .delay_us = vhal_delay_us,
        .spi_transfer = vhal_spi_transfer,
    };
    return h;
}

/* ---------------- Test Suite ---------------- */
static void test_auto_enumeration_all_stack_depths(void) {
    /* 0 layers -> cleanly returns -4 */
    virtual_bus_t bus0;
    vbus_init(&bus0, 0);
    ads1299_stack_t stk0;
    cheapbci_hal_t hal0 = make_vhal(&bus0);
    assert(ads1299_stack_init(&stk0, &hal0) == -4);

    /* Test 1, 2, 4, and full 8-layer (64-channel) stacks */
    const uint8_t depths[] = { 1, 2, 4, 8 };
    for (size_t d = 0; d < sizeof(depths); d++) {
        uint8_t n = depths[d];
        virtual_bus_t bus;
        vbus_init(&bus, n);
        ads1299_stack_t stk;
        cheapbci_hal_t hal = make_vhal(&bus);

        int detected = ads1299_stack_init(&stk, &hal);
        assert(detected == (int)n);
        assert(stk.num_layers == n);

        /* Configure 500 SPS, 24x gain, SRB1 referential */
        assert(ads1299_stack_configure(&stk, CHEAPBCI_SR_500, ADS_GAIN_24, ADS_MUX_NORMAL, true) == 0);

        /* CRITICAL: Verify ONLY Layer 0 is RLD Master (PD_BIAS=1 -> 0xEC),
         * and ALL Layers 1..n-1 are RLD Slaves (PD_BIAS=0 -> 0xE0)! */
        assert(bus.chips[0].regs[ADS_REG_CONFIG3] == ADS_CONFIG3_RLD_MASTER);
        for (uint8_t i = 1; i < n; i++) {
            assert(bus.chips[i].regs[ADS_REG_CONFIG3] == ADS_CONFIG3_RLD_SLAVE);
        }
        /* Verify SRB1=1, CLK_EN=0 (external 2.048MHz osc), DAISY_EN=1 on all layers */
        for (uint8_t i = 0; i < n; i++) {
            assert(bus.chips[i].regs[ADS_REG_CONFIG1] == (ADS_CONFIG1_BASE | ADS_DR_500SPS));
            assert(bus.chips[i].regs[ADS_REG_MISC1] == ADS_MISC1_SRB1_ON);
            assert(bus.chips[i].regs[ADS_REG_BIAS_SENSP] == 0xFF);
            for (uint8_t ch = 0; ch < 8; ch++) {
                assert(bus.chips[i].regs[ADS_REG_CH1SET + ch] == (ADS_GAIN_24 | ADS_MUX_NORMAL));
            }
        }
    }
    printf("[PASS] test_auto_enumeration_all_stack_depths (0, 1, 2, 4, 8 layers & single-master RLD)\n");
}

static void test_64ch_acquisition_sign_extension_and_lead_off(void) {
    virtual_bus_t bus;
    vbus_init(&bus, 8);
    ads1299_stack_t stk;
    cheapbci_hal_t hal = make_vhal(&bus);
    assert(ads1299_stack_init(&stk, &hal) == 8);
    assert(ads1299_stack_configure(&stk, CHEAPBCI_SR_1000, ADS_GAIN_24, ADS_MUX_NORMAL, true) == 0);
    assert(ads1299_stack_start(&stk) == 0);

    /* Inject boundary 24-bit values + synthetic multi-channel EEG across all 64 channels */
    int32_t expected[CHEAPBCI_MAX_CHANNELS];
    for (int l = 0; l < 8; l++) {
        for (int c = 0; c < 8; c++) {
            int idx = l * 8 + c;
            int32_t val;
            if (idx == 0)       val = 8388607;   /* +FS */
            else if (idx == 1)  val = -8388608;  /* -FS */
            else if (idx == 2)  val = -1;        /* 0xFFFFFF */
            else if (idx == 3)  val = 0;
            else                val = (int32_t)((idx - 32) * 12345);
            bus.chips[l].next_samples[c] = val;
            expected[idx] = val;
        }
    }
    /* Inject lead-off fault on Layer 0 Ch 1 (bit 0) and Layer 7 Ch 8 (bit 63) */
    bus.chips[0].loff_p_fault = 0x01;
    bus.chips[7].loff_p_fault = 0x80;

    cheapbci_frame_t frame;
    assert(ads1299_stack_read_frame(&stk, 1234567u, 3840u, &frame) == 0);
    assert(frame.num_layers == 8);
    assert(frame.timestamp_us == 1234567u);
    assert(frame.vbat_mv == 3840u);
    assert(frame.loff_statp_mask == ((1ULL << 0) | (1ULL << 63)));
    assert((frame.status_flags & CHEAPBCI_FLAG_LEAD_OFF_ANY) != 0);

    for (int i = 0; i < 64; i++) {
        assert(frame.samples[i] == expected[i]);
    }
    /* Check microvolt scaling accuracy (+FS @ 24x gain = 4.5V / 24 = 187500 uV) */
    double fs_uv = ads1299_counts_to_uv(8388607, ADS_GAIN_24);
    assert(fabs(fs_uv - 187500.0) < 0.01);

    /* Toggle per-channel impedance test on Ch 0 (Layer 0) and Ch 63 (Layer 7) */
    assert(ads1299_stack_set_impedance_test(&stk, 0, true) == 0);
    assert(ads1299_stack_set_impedance_test(&stk, 63, true) == 0);
    assert(bus.chips[0].regs[ADS_REG_LOFF] == ADS_LOFF_AC_6NA);
    assert(bus.chips[0].regs[ADS_REG_LOFF_SENSP] == 0x01);
    assert(bus.chips[7].regs[ADS_REG_LOFF_SENSP] == 0x80);
    assert(ads1299_stack_set_impedance_test(&stk, 63, false) == 0);
    assert(bus.chips[7].regs[ADS_REG_LOFF_SENSP] == 0x00);
    assert(bus.chips[7].regs[ADS_REG_LOFF] == ADS_LOFF_OFF);

    assert(ads1299_stack_stop(&stk) == 0);
    printf("[PASS] test_64ch_acquisition_sign_extension_and_lead_off (64ch +FS/-FS/imp verified)\n");
}

static void test_protocol_framing_crc_and_openbci(const char *golden_out_path) {
    cheapbci_frame_t in, out;
    memset(&in, 0, sizeof(in));
    in.num_layers = 8;
    in.sample_rate_code = CHEAPBCI_SR_250;
    in.timestamp_us = 0x12345678u;
    in.vbat_mv = 3920u;
    in.status_flags = CHEAPBCI_FLAG_LEAD_OFF_ANY;
    for (int i = 0; i < 64; i++) {
        in.samples[i] = (i % 2 == 0) ? (i * 1000 + 7) : -(i * 1000 + 13);
    }

    uint8_t wire[CHEAPBCI_MAX_PACKET_BYTES];
    size_t n = cheapbci_encode_frame(&in, 0xBEEFu, CHEAPBCI_PKT_EEG_DATA, wire, sizeof(wire));
    assert(n == 208u); /* 14B header + 192B 64ch + 2B CRC16 = 208B (fits 1 BLE 5.0 247B packet!) */

    uint16_t seq = 0;
    uint8_t ptype = 0;
    assert(cheapbci_decode_frame(wire, n, &out, &seq, &ptype) == 0);
    assert(seq == 0xBEEFu);
    assert(ptype == CHEAPBCI_PKT_EEG_DATA);
    assert(out.num_layers == 8);
    assert(out.timestamp_us == 0x12345678u);
    assert(out.vbat_mv == 3920u);
    assert(out.status_flags == CHEAPBCI_FLAG_LEAD_OFF_ANY);
    for (int i = 0; i < 64; i++) {
        assert(out.samples[i] == in.samples[i]);
    }

    /* Single-bit corruption MUST be rejected by CRC16-CCITT! */
    wire[50] ^= 0x01u;
    assert(cheapbci_decode_frame(wire, n, &out, &seq, &ptype) == -6);
    wire[50] ^= 0x01u; /* Restore */

    /* OpenBCI 33-byte Cyton compatibility check */
    uint8_t obci[OPENBCI_PACKET_BYTES];
    int16_t aux[3] = { 3920, 8, -42 };
    assert(cheapbci_pack_openbci_33byte(&in, 0x77u, 0, aux, obci) == 33u);
    assert(obci[0] == OPENBCI_START_BYTE && obci[1] == 0x77u && obci[32] == OPENBCI_STOP_BYTE);
    for (int c = 0; c < 8; c++) {
        assert(ads1299_decode_i24_be(&obci[2 + c * 3]) == in.samples[c]);
    }

    /* Optionally write C-encoded golden packets for cross-language Python decoder tests */
    if (golden_out_path) {
        FILE *fp = fopen(golden_out_path, "wb");
        assert(fp != NULL);
        assert(fwrite(wire, 1, n, fp) == n);
        assert(fwrite(obci, 1, sizeof(obci), fp) == sizeof(obci));
        fclose(fp);
    }
    printf("[PASS] test_protocol_framing_crc_and_openbci (208B 64ch CRC16 + 33B OpenBCI)\n");
}

int main(int argc, char **argv) {
    const char *golden = (argc >= 2) ? argv[1] : NULL;
    test_auto_enumeration_all_stack_depths();
    test_64ch_acquisition_sign_extension_and_lead_off();
    test_protocol_framing_crc_and_openbci(golden);
    printf("ALL C FIRMWARE & 8-LAYER VIRTUAL HARDWARE TESTS PASSED 100%%!\n");
    return 0;
}
