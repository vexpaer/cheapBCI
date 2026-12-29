/**
 * @file ads1299_stack.h
 * @brief Modular 1..8 layer (8..64 channel) ADS1299 Lego-stack driver with HAL abstraction.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "ads1299_regs.h"
#include "cheapbci_pins.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    CHEAPBCI_SR_250  = 0,
    CHEAPBCI_SR_500  = 1,
    CHEAPBCI_SR_1000 = 2,
    CHEAPBCI_SR_2000 = 3,
} cheapbci_sample_rate_t;

/**
 * Hardware Abstraction Layer implemented by ESP-IDF SPI/GPIO on target
 * or by the virtual 8-layer ADS1299 bus simulator on host tests.
 */
typedef struct {
    void *ctx;
    void (*cs_set)(void *ctx, uint8_t layer, bool active_low_asserted);
    void (*reset_set)(void *ctx, bool active_low_asserted);
    void (*start_set)(void *ctx, bool high);
    void (*delay_us)(void *ctx, uint32_t us);
    int  (*spi_transfer)(void *ctx, const uint8_t *tx, uint8_t *rx, size_t len);
} cheapbci_hal_t;

typedef struct {
    uint8_t  num_layers;                              /* Detected layers: 1..8 */
    uint8_t  layer_ids[CHEAPBCI_MAX_LAYERS];          /* Raw ID register per slot */
    bool     layer_present[CHEAPBCI_MAX_LAYERS];      /* True if ADS1299-8 responded */
    uint8_t  slot_to_cs[CHEAPBCI_MAX_LAYERS];         /* Dense index -> CS slot (0..7) */
    cheapbci_sample_rate_t sample_rate;
    uint8_t  gain_code;                               /* ADS_GAIN_24 default */
    uint8_t  input_mux;                               /* ADS_MUX_NORMAL default */
    bool     srb1_enabled;                            /* True = shared REF_BUS montage */
    bool     streaming;
    cheapbci_hal_t hal;
} ads1299_stack_t;

typedef struct {
    uint32_t timestamp_us;
    uint8_t  num_layers;
    uint8_t  sample_rate_code;
    uint16_t vbat_mv;
    uint16_t status_flags;
    uint64_t loff_statp_mask;                         /* Bit k = Ch k+1 positive lead-off (0..63) */
    uint64_t loff_statn_mask;                         /* Bit k = Ch k+1 negative lead-off (0..63) */
    int32_t  samples[CHEAPBCI_MAX_CHANNELS];          /* Sign-extended 24-bit signed counts */
} cheapbci_frame_t;

/* Core API */
int  ads1299_stack_init(ads1299_stack_t *stk, const cheapbci_hal_t *hal);
int  ads1299_stack_configure(ads1299_stack_t *stk,
                             cheapbci_sample_rate_t sr,
                             uint8_t gain_code,
                             uint8_t input_mux,
                             bool srb1_enable);
int  ads1299_stack_start(ads1299_stack_t *stk);
int  ads1299_stack_stop(ads1299_stack_t *stk);
int  ads1299_stack_read_frame(ads1299_stack_t *stk,
                              uint32_t timestamp_us,
                              uint16_t vbat_mv,
                              cheapbci_frame_t *out);
int  ads1299_stack_set_impedance_test(ads1299_stack_t *stk,
                                      uint8_t channel_idx,
                                      bool enable);

/* Low-level register helpers */
int  ads1299_write_cmd(ads1299_stack_t *stk, uint8_t cs_slot, uint8_t cmd);
int  ads1299_read_reg(ads1299_stack_t *stk, uint8_t cs_slot, uint8_t reg, uint8_t *val);
int  ads1299_write_reg(ads1299_stack_t *stk, uint8_t cs_slot, uint8_t reg, uint8_t val);

/* Utility: sign-extend 24-bit big-endian sample to int32_t and convert to microvolts */
int32_t ads1299_decode_i24_be(const uint8_t b[3]);
double  ads1299_counts_to_uv(int32_t counts, uint8_t gain_code);
uint16_t cheapbci_sample_rate_hz(cheapbci_sample_rate_t sr);

#ifdef __cplusplus
}
#endif
