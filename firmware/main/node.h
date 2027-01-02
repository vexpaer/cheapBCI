#pragma once
#include "frame.h"
#include "driver/usb_serial_jtag.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_timer.h"
#include "esp_rom_sys.h"
#include "esp_check.h"
enum {REFEN=2,DRDY=4,MISO=5,SCK=6,CS=7,START=8,RST=9,MOSI=10,ROOT=11,CHILD_N=12,PTX=13,PRX=14,CTX=15,CRX=16,PGOOD_N=17};
void fail(const char *msg) __attribute__((noreturn));
#define REQUIRE(x) do{if(!(x))fail(#x);}while(0)
void afe_init(config_t c,bool root);
void afe_arm(bool external,bool root);
void afe_read(uint8_t *dst);
void radio_init(int mode);
bool publish(const uint8_t *p,int n);
