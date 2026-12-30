#include "node.h"
#include "driver/spi_master.h"
static spi_device_handle_t spi;
static void transfer(const uint8_t *tx,uint8_t *rx,int size){
    spi_transaction_t t={.length=size*8,.tx_buffer=tx,.rx_buffer=rx};
    gpio_set_level(CS,0);
    ESP_ERROR_CHECK(spi_device_polling_transmit(spi,&t));
    esp_rom_delay_us(4);
    gpio_set_level(CS,1);
    esp_rom_delay_us(4);
}
static void cmd(uint8_t byte){transfer(&byte,NULL,1);}
static uint8_t rd(int reg){
    uint8_t t[]={0x20|reg,0,0},r[3];
    transfer(t,r,3);return r[2];
}
static void setreg(int reg,uint8_t val,uint8_t mask){
    uint8_t t[]={0x40|reg,0,val};
    transfer(t,NULL,3);
    REQUIRE(((rd(reg)^val)&mask)==0);
}
void afe_init(config_t c,bool root){
    gpio_set_level(CS,1);gpio_set_direction(CS,GPIO_MODE_OUTPUT);
    gpio_set_level(RST,0);gpio_set_direction(RST,GPIO_MODE_OUTPUT);
    spi_bus_config_t bus={.mosi_io_num=MOSI,.miso_io_num=MISO,.sclk_io_num=SCK,
        .quadwp_io_num=-1,.quadhd_io_num=-1,.max_transfer_sz=32};
    spi_device_interface_config_t dev={.mode=1,.clock_speed_hz=2000000,.spics_io_num=-1,.queue_size=1};
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST,&bus,SPI_DMA_DISABLED));
    ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST,&dev,&spi));
    vTaskDelay(pdMS_TO_TICKS(10));gpio_set_level(RST,1);
    vTaskDelay(pdMS_TO_TICKS(200));cmd(0x11);
    REQUIRE((rd(0)&31)==0x1e);
    // Preserve the silicon revision's reserved fields in CONFIG1..3.
    setreg(1,(rd(1)&0x98)|0x40|(root?0x20:0)|(c.sps==250?6:c.sps==500?5:4),0x67);
    setreg(2,(rd(2)&0xe0)|(c.mux==5?0x10:0),0x17);
    setreg(3,(rd(3)&0x60)|0x80,0x9e);
    for(int i=5;i<=12;i++)setreg(i,(gainbits(c.gain)<<4)|c.mux,255);
    setreg(13,0,255);setreg(14,0,255);
    setreg(0x15,0,0x20); // INnN wired to REF; no SRB drive
    // Table 7.5 gives a typical 150 ms, no guaranteed maximum.
    // Qualify 100 uF settling across cell voltage and temperature on first article.
    vTaskDelay(pdMS_TO_TICKS(1000));
}
void afe_arm(bool external,bool root){
    if(external){
        // Each input harness has its own local REF follower. No shared analog output.
        ESP_ERROR_CHECK(gpio_set_level(REFEN,1));
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    if(external&&root){
        setreg(13,255,255);
        setreg(3,(rd(3)&0x60)|0x8c,0x9e);
        vTaskDelay(pdMS_TO_TICKS(250));
    }
    cmd(0x10);
}
void afe_read(uint8_t *dst){
    uint8_t t[27]={0},r[27];
    transfer(t,r,27);
    REQUIRE((r[0]&240)==0xc0);
    memcpy(dst,r+3,24);
}
