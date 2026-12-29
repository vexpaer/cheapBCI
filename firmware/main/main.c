/**
 * @file main.c
 * @brief cheapBCI v1.1 ESP32-S3-WROOM-1-N16R8 ESP-IDF v5.x Firmware.
 *
 * Dual-core architecture:
 *   - Core 1 (PRO/APP isolated): Layer-1 /DRDY ISR (GPIO10) -> 8 MHz FSPI Mode-1 DMA burst read
 *     across all auto-detected 1..8 cheapBCI-AFE8 layers (8..64 synchronized channels) -> ring buffer.
 *   - Core 0: USB-Serial-JTAG binary framing (cheapBCI v1 or OpenBCI 33-byte compat),
 *     interactive command shell (`b`=start, `s`=stop, `1..4`=250..2000 SPS, `t`=test signal,
 *     `n`=normal EEG, `z`=impedance toggle, `o`=OpenBCI mode, `c`=cheapBCI 64ch mode, `i`=info JSON),
 *     and ADC1_CH0 LiPo battery voltage monitoring.
 */
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "driver/usb_serial_jtag.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#include "ads1299_stack.h"
#include "cheapbci_pins.h"
#include "cheapbci_protocol.h"

static const char *TAG = "cheapBCI";

typedef struct {
    spi_device_handle_t spi;
    spi_device_handle_t registers;
} esp32_hal_ctx_t;

static ads1299_stack_t s_stack;
static esp32_hal_ctx_t s_hal_ctx;
static adc_oneshot_unit_handle_t s_adc1;
static SemaphoreHandle_t s_drdy_sem;
static SemaphoreHandle_t s_stack_lock;
static QueueHandle_t s_frame_q;
static volatile bool s_openbci_mode = false;
static volatile bool s_impedance_on = false;
static volatile uint16_t s_vbat_mv = 3800;

/* ---------------- ESP32-S3 HAL Callbacks ---------------- */
static void hal_cs_set(void *ctx, uint8_t layer, bool asserted) {
    (void)ctx;
    if (layer < CHEAPBCI_MAX_LAYERS) {
        gpio_set_level((gpio_num_t)CHEAPBCI_CS_PINS[layer], asserted ? 0 : 1);
    }
}

static void hal_reset_set(void *ctx, bool asserted) {
    (void)ctx;
    gpio_set_level((gpio_num_t)CHEAPBCI_PIN_RESET_N, asserted ? 0 : 1);
}

static void hal_start_set(void *ctx, bool high) {
    (void)ctx;
    gpio_set_level((gpio_num_t)CHEAPBCI_PIN_START, high ? 1 : 0);
}

static void hal_delay_us(void *ctx, uint32_t us) {
    (void)ctx;
    if (us >= 10000) {
        vTaskDelay(pdMS_TO_TICKS(us / 1000));
    } else {
        esp_rom_delay_us(us);
    }
}

static int hal_spi_transfer(void *ctx, const uint8_t *tx, uint8_t *rx, size_t len) {
    esp32_hal_ctx_t *h = (esp32_hal_ctx_t *)ctx;
    spi_transaction_t t;
    memset(&t, 0, sizeof(t));
    t.length = len * 8;
    t.tx_buffer = tx;
    t.rx_buffer = rx;
    /* SBAS499C 9.5.3. RREG and WREG need four master clocks per byte.
     * Both handles use the same manually asserted CS. RDATA stays at 8 MHz. */
    const uint8_t opcode = tx[0] & 0xE0u;
    bool reg = opcode == ADS_CMD_RREG || opcode == ADS_CMD_WREG;
    return (spi_device_polling_transmit(reg ? h->registers : h->spi, &t) == ESP_OK) ? 0 : -1;
}

/* ---------------- Layer-1 /DRDY Falling-Edge ISR ---------------- */
static void IRAM_ATTR drdy_isr_handler(void *arg) {
    (void)arg;
    BaseType_t woken = pdFALSE;
    xSemaphoreGiveFromISR(s_drdy_sem, &woken);
    if (woken) {
        portYIELD_FROM_ISR();
    }
}

/* ---------------- Core 1: Real-Time ADS1299 Acquisition Task ---------------- */
static void acquisition_task(void *arg) {
    (void)arg;
    cheapbci_frame_t frame;
    while (1) {
        if (xSemaphoreTake(s_drdy_sem, pdMS_TO_TICKS(50)) == pdTRUE) {
            uint32_t ts = (uint32_t)(esp_timer_get_time() & 0xFFFFFFFFu);
            xSemaphoreTake(s_stack_lock, portMAX_DELAY);
            if (s_stack.streaming && ads1299_stack_read_frame(&s_stack, ts, s_vbat_mv, &frame) == 0) {
                if (s_impedance_on) {
                    frame.status_flags |= CHEAPBCI_FLAG_IMPEDANCE;
                }
                xQueueSend(s_frame_q, &frame, 0);
            }
            xSemaphoreGive(s_stack_lock);
        }
    }
}

/* ---------------- Core 0: USB-CDC Transport & Command Parser ---------------- */
static void send_stack_info_json(void) {
    char buf[256];
    int n = snprintf(
        buf, sizeof(buf),
        "{\"board\":\"cheapBCI-v1.1\",\"layers\":%u,\"channels\":%u,\"sr_hz\":%u,\"vbat_mv\":%u,\"mode\":\"%s\"}\r\n",
        (unsigned)s_stack.num_layers,
        (unsigned)(s_stack.num_layers * CHEAPBCI_CH_PER_LAYER),
        (unsigned)cheapbci_sample_rate_hz(s_stack.sample_rate),
        (unsigned)s_vbat_mv,
        s_openbci_mode ? "openbci33" : "cheapbci_v1"
    );
    if (n > 0) {
        usb_serial_jtag_write_bytes((const uint8_t *)buf, (size_t)n, pdMS_TO_TICKS(20));
    }
}

static void handle_command(uint8_t cmd) {
    switch (cmd) {
        case 'b': /* Begin synchronized streaming */
            ads1299_stack_start(&s_stack);
            gpio_set_level((gpio_num_t)CHEAPBCI_PIN_LED_STAT, 1);
            break;
        case 's': /* Stop streaming */
            ads1299_stack_stop(&s_stack);
            gpio_set_level((gpio_num_t)CHEAPBCI_PIN_LED_STAT, 0);
            break;
        case '1': ads1299_stack_configure(&s_stack, CHEAPBCI_SR_250,  s_stack.gain_code, s_stack.input_mux, true); break;
        case '2': ads1299_stack_configure(&s_stack, CHEAPBCI_SR_500,  s_stack.gain_code, s_stack.input_mux, true); break;
        case '3': ads1299_stack_configure(&s_stack, CHEAPBCI_SR_1000, s_stack.gain_code, s_stack.input_mux, true); break;
        case '4': ads1299_stack_configure(&s_stack, CHEAPBCI_SR_2000, s_stack.gain_code, s_stack.input_mux, true); break;
        case 't': /* Internal 1 Hz square-wave calibration test signal */
            ads1299_stack_configure(&s_stack, s_stack.sample_rate, ADS_GAIN_1, ADS_MUX_TEST_SIG, false);
            break;
        case 'n': /* Normal 24x EEG SRB1 referential montage */
            ads1299_stack_configure(&s_stack, s_stack.sample_rate, ADS_GAIN_24, ADS_MUX_NORMAL, true);
            break;
        case 'z': /* Toggle 6 nA AC impedance mode across all channels */
            s_impedance_on = !s_impedance_on;
            for (uint8_t ch = 0; ch < s_stack.num_layers * CHEAPBCI_CH_PER_LAYER; ch++) {
                ads1299_stack_set_impedance_test(&s_stack, ch, s_impedance_on);
            }
            break;
        case 'o': s_openbci_mode = true;  break;
        case 'c': s_openbci_mode = false; break;
        case 'i': send_stack_info_json(); break;
        default:  break;
    }
}

static void transport_task(void *arg) {
    (void)arg;
    cheapbci_frame_t frame;
    uint8_t wire[CHEAPBCI_MAX_PACKET_BYTES];
    uint16_t seq = 0;
    uint32_t last_bat_ms = 0;

    while (1) {
        /* Non-blocking command poll over native USB-C */
        uint8_t cmd = 0;
        if (usb_serial_jtag_read_bytes(&cmd, 1, 0) == 1) {
            xSemaphoreTake(s_stack_lock, portMAX_DELAY);
            handle_command(cmd);
            xSemaphoreGive(s_stack_lock);
        }

        /* Periodic battery voltage read every 1 s (100k/100k divider -> VBAT = 2 * V_ADC) */
        uint32_t now_ms = (uint32_t)(esp_timer_get_time() / 1000u);
        if (now_ms - last_bat_ms >= 1000u) {
            last_bat_ms = now_ms;
            int raw = 0;
            if (adc_oneshot_read(s_adc1, ADC_CHANNEL_0, &raw) == ESP_OK) {
                /* 12-bit ADC @ 11dB attenuation (~3.1V FS) x 2 divider */
                s_vbat_mv = (uint16_t)(((uint32_t)raw * 3100u * 2u) / 4095u);
            }
        }

        if (xQueueReceive(s_frame_q, &frame, pdMS_TO_TICKS(5)) == pdTRUE) {
            if (s_openbci_mode) {
                int16_t aux[3] = { (int16_t)s_vbat_mv, (int16_t)frame.num_layers, 0 };
                size_t n = cheapbci_pack_openbci_33byte(&frame, (uint8_t)(seq & 0xFFu), 0, aux, wire);
                if (n > 0) usb_serial_jtag_write_bytes(wire, n, pdMS_TO_TICKS(10));
            } else {
                uint8_t ptype = s_impedance_on ? CHEAPBCI_PKT_IMPEDANCE : CHEAPBCI_PKT_EEG_DATA;
                size_t n = cheapbci_encode_frame(&frame, seq, ptype, wire, sizeof(wire));
                if (n > 0) usb_serial_jtag_write_bytes(wire, n, pdMS_TO_TICKS(10));
            }
            seq++;
        }
    }
}

void app_main(void) {
    /* 1. Initialize USB-Serial-JTAG for high-speed native USB-C streaming */
    usb_serial_jtag_driver_config_t usb_cfg = {
        .tx_buffer_size = 4096,
        .rx_buffer_size = 512,
    };
    usb_serial_jtag_driver_install(&usb_cfg);

    /* 2. Configure CS0..CS7, START, RESET_N, LED_STAT outputs */
    uint64_t out_mask = (1ULL << CHEAPBCI_PIN_START) |
                        (1ULL << CHEAPBCI_PIN_RESET_N) |
                        (1ULL << CHEAPBCI_PIN_LED_STAT);
    for (int i = 0; i < CHEAPBCI_MAX_LAYERS; i++) {
        out_mask |= (1ULL << CHEAPBCI_CS_PINS[i]);
    }
    gpio_config_t io_out = {
        .pin_bit_mask = out_mask,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&io_out);
    gpio_set_level((gpio_num_t)CHEAPBCI_PIN_RESET_N, 1);

    /* 3. Configure ADC1_CH0 (GPIO1) for VBAT_ADC */
    adc_oneshot_unit_init_cfg_t adc_init = { .unit_id = ADC_UNIT_1 };
    adc_oneshot_new_unit(&adc_init, &s_adc1);
    adc_oneshot_chan_cfg_t adc_ch = { .bitwidth = ADC_BITWIDTH_12, .atten = ADC_ATTEN_DB_12 };
    adc_oneshot_config_channel(s_adc1, ADC_CHANNEL_0, &adc_ch);

    /* 4. Configure ESP32-S3 FSPI (SPI2_HOST) @ 8 MHz, SPI Mode 1 (CPOL=0, CPHA=1) */
    spi_bus_config_t buscfg = {
        .mosi_io_num = CHEAPBCI_PIN_SPI_MOSI,
        .miso_io_num = CHEAPBCI_PIN_SPI_MISO,
        .sclk_io_num = CHEAPBCI_PIN_SPI_SCLK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = 64,
    };
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &buscfg, SPI_DMA_CH_AUTO));

    spi_device_interface_config_t devcfg = {
        .clock_speed_hz = CHEAPBCI_SPI_CLOCK_HZ,
        .mode = 1,                  /* ADS1299 requires SPI Mode 1 (CPOL=0, CPHA=1)! */
        .spics_io_num = -1,         /* Manual CS0..CS7 via hardware pin-shift bus */
        .queue_size = 1,
    };
    ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &devcfg, &s_hal_ctx.spi));

    devcfg.clock_speed_hz = CHEAPBCI_REG_CLOCK_HZ;
    ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &devcfg, &s_hal_ctx.registers));
    s_stack_lock = xSemaphoreCreateMutex();
    ESP_ERROR_CHECK(s_stack_lock ? ESP_OK : ESP_ERR_NO_MEM);

    /* 5. Discover U9 and up to seven AFE8 boards. */
    cheapbci_hal_t hal = {
        .ctx = &s_hal_ctx,
        .cs_set = hal_cs_set,
        .reset_set = hal_reset_set,
        .start_set = hal_start_set,
        .delay_us = hal_delay_us,
        .spi_transfer = hal_spi_transfer,
    };
    int n_layers = ads1299_stack_init(&s_stack, &hal);
    if (n_layers <= 0 || !s_stack.layer_present[0]) {
        ESP_LOGE(TAG, "Base8 U9 missing (rc=%d). Check SPI and power.", n_layers);
        return;
    }
    ESP_LOGI(TAG, "Detected %d cheapBCI-AFE8 layer(s) = %d EEG channels!", n_layers, n_layers * 8);
    ESP_ERROR_CHECK(ads1299_stack_configure(&s_stack, CHEAPBCI_SR_250, ADS_GAIN_24, ADS_MUX_NORMAL, true) == 0 ? ESP_OK : ESP_FAIL);

    /* 6. Install Layer-1 /DRDY falling-edge interrupt (GPIO10) */
    s_drdy_sem = xSemaphoreCreateBinary();
    s_frame_q  = xQueueCreate(64, sizeof(cheapbci_frame_t));

    gpio_config_t io_drdy = {
        .pin_bit_mask = (1ULL << CHEAPBCI_PIN_DRDY_L1),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .intr_type = GPIO_INTR_NEGEDGE,
    };
    gpio_config(&io_drdy);
    gpio_install_isr_service(0);
    gpio_isr_handler_add((gpio_num_t)CHEAPBCI_PIN_DRDY_L1, drdy_isr_handler, NULL);

    /* 7. Spawn isolated Core-1 Acquisition & Core-0 Transport tasks */
    xTaskCreatePinnedToCore(acquisition_task, "bci_acq", 4096, NULL, configMAX_PRIORITIES - 2, NULL, 1);
    xTaskCreatePinnedToCore(transport_task,   "bci_tx",  4096, NULL, 5, NULL, 0);
    send_stack_info_json();
}
