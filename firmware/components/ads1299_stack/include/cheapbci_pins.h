/**
 * @file cheapbci_pins.h
 * @brief Hardware pin definitions for cheapBCI-Base8 v1.1 (ESP32-S3-WROOM-1-N16R8).
 *        See hardware/cheapBCI-Base8/cheapBCI-Base8.kicad_sch.
 */
#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define CHEAPBCI_MAX_LAYERS        8
#define CHEAPBCI_CH_PER_LAYER      8
#define CHEAPBCI_MAX_CHANNELS      (CHEAPBCI_MAX_LAYERS * CHEAPBCI_CH_PER_LAYER)

/* CS0 selects U9. CS1..CS7 reach J4.13..19. J4.20 is pulled high. */
#define CHEAPBCI_PIN_CS0           4   /* WROOM Pin 4  -> Layer 1 (Ch 1-8)   */
#define CHEAPBCI_PIN_CS1           5   /* WROOM Pin 5  -> Layer 2 (Ch 9-16)  */
#define CHEAPBCI_PIN_CS2           6   /* WROOM Pin 6  -> Layer 3 (Ch 17-24) */
#define CHEAPBCI_PIN_CS3           7   /* WROOM Pin 7  -> Layer 4 (Ch 25-32) */
#define CHEAPBCI_PIN_CS4           15  /* WROOM Pin 8  -> Layer 5 (Ch 33-40) */
#define CHEAPBCI_PIN_CS5           16  /* WROOM Pin 9  -> Layer 6 (Ch 41-48) */
#define CHEAPBCI_PIN_CS6           17  /* WROOM Pin 10 -> Layer 7 (Ch 49-56) */
#define CHEAPBCI_PIN_CS7           18  /* WROOM Pin 11 -> Layer 8 (Ch 57-64) */

static const int CHEAPBCI_CS_PINS[CHEAPBCI_MAX_LAYERS] = {
    CHEAPBCI_PIN_CS0, CHEAPBCI_PIN_CS1, CHEAPBCI_PIN_CS2, CHEAPBCI_PIN_CS3,
    CHEAPBCI_PIN_CS4, CHEAPBCI_PIN_CS5, CHEAPBCI_PIN_CS6, CHEAPBCI_PIN_CS7,
};

/* Synchronized FSPI Bus (Buffered via U7 SN74LVC244APWR + 33R series resistors) */
#define CHEAPBCI_PIN_DRDY_L1       10  /* WROOM Pin 18: Layer 1 /DRDY IRQ (falling edge) */
#define CHEAPBCI_PIN_SPI_MOSI      11  /* WROOM Pin 19: FSPI MOSI -> U7 -> 33R -> J4.P7  */
#define CHEAPBCI_PIN_SPI_SCLK      12  /* WROOM Pin 20: FSPI SCLK -> U7 -> 33R -> J4.P6  */
#define CHEAPBCI_PIN_SPI_MISO      13  /* WROOM Pin 21: FSPI MISO <- J4.P8               */
#define CHEAPBCI_PIN_START         14  /* WROOM Pin 22: Sync START -> U7 -> 33R -> J4.P9 */
#define CHEAPBCI_PIN_RESET_N       21  /* WROOM Pin 23: Global /RESET -> U7 -> 33R -> J4.P10 */

/* System Housekeeping (strictly avoids PSRAM GPIO35-37 and strapping GPIO3/45/46) */
#define CHEAPBCI_PIN_VBAT_ADC      1   /* WROOM Pin 39: ADC1_CH0 (100k/100k divider) */
#define CHEAPBCI_PIN_LED_STAT      2   /* WROOM Pin 38: Blue status LED (active HIGH) */
#define CHEAPBCI_PIN_BOOT_BTN      0   /* WROOM Pin 27: Boot/user tactile button (active LOW) */

/* ADS1299 SPI Timing Parameters (SPI Mode 1: CPOL=0, CPHA=1, f_CLK = 2.048 MHz) */
#define CHEAPBCI_REG_CLOCK_HZ      2000000  /* 4 us per byte > 4 / 2.048 MHz */
#define CHEAPBCI_SPI_CLOCK_HZ      8000000  /* 8 MHz SCLK -> 64ch burst read in ~260 us (< 1000 us @ 1 kSPS!) */
#define CHEAPBCI_ADS_VREF_UV       4500000.0 /* Internal 4.5 V reference in microvolts */

#ifdef __cplusplus
}
#endif
