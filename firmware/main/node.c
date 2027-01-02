#include "node.h"
#include "nvs_flash.h"
#include "nvs.h"
#include <stdio.h>
static config_t cfg={250,12,1,NOW,0};
static bool master,child,active;
static volatile unsigned radio_drops, queue_drops;
static void console(const char *s){
    if(usb_serial_jtag_is_driver_installed())
        usb_serial_jtag_write_bytes(s,strlen(s),pdMS_TO_TICKS(10));
}
static int rank,nodes;
typedef struct {uint32_t seq;uint8_t raw[24];} row_t;
static QueueHandle_t samples;
static TaskHandle_t sampler;
static volatile uint32_t edge;
void fail(const char *msg){
    gpio_set_level(REFEN,0);
    if(active){
        if(master)gpio_set_level(START,0);
        gpio_set_level(RST,0);
    }
    console("STOP ");console(msg);console("\n");
    for(;;)vTaskDelay(pdMS_TO_TICKS(1000));
}
static void port(int id,int tx,int rx,int baud){
    uart_config_t conf={.baud_rate=baud,.data_bits=UART_DATA_8_BITS,.parity=UART_PARITY_DISABLE,
        .stop_bits=UART_STOP_BITS_1,.flow_ctrl=UART_HW_FLOWCTRL_DISABLE,.source_clk=UART_SCLK_DEFAULT};
    ESP_ERROR_CHECK(uart_param_config(id,&conf));
    ESP_ERROR_CHECK(uart_set_pin(id,tx,rx,UART_PIN_NO_CHANGE,UART_PIN_NO_CHANGE));
    ESP_ERROR_CHECK(uart_driver_install(id,4096,4096,0,NULL,0));
    ESP_ERROR_CHECK(uart_set_rx_timeout(id,2));
    ESP_ERROR_CHECK(uart_set_rx_full_threshold(id,80));
}
static void settings(void){
    nvs_handle_t h;size_t size=sizeof(cfg);
    ESP_ERROR_CHECK(nvs_open("cb2",NVS_READWRITE,&h));
    esp_err_t rc=nvs_get_blob(h,"settings",&cfg,&size);
    REQUIRE(rc==ESP_ERR_NVS_NOT_FOUND||(rc==ESP_OK&&size==sizeof(cfg)&&valid(cfg)));
    int64_t prompt=0;
    char line[80]={0};
    int n=0;
    int64_t deadline=esp_timer_get_time()+4000000;
    while(n<79&&esp_timer_get_time()<deadline){
        if(!n && esp_timer_get_time()>=prompt){
            console("CB2 READY\n");
            prompt=esp_timer_get_time()+250000;
        }
        if(usb_serial_jtag_read_bytes(line+n,1,pdMS_TO_TICKS(20))!=1)continue;
        if(line[n++]!='\n')continue;
        int r,g,m,t,b;
        if(sscanf(line,"SET %d %d %d %d %d",&r,&g,&m,&t,&b)==5 &&
           r>=0&&r<=1000&&g>=0&&g<=24&&m>=0&&m<=5&&t>=0&&t<=3&&b>=0&&b<=8){
            config_t requested={r,g,m,t,b};REQUIRE(valid(requested)&&(m!=0||b||t==BRIDGE));cfg=requested;
            ESP_ERROR_CHECK(nvs_set_blob(h,"settings",&cfg,sizeof(cfg)));
            ESP_ERROR_CHECK(nvs_commit(h));console("OK\n");break;
        }
        n=0;memset(line,0,sizeof(line));
    }
    nvs_close(h);
}
static void receive(int id,uint8_t *p,int length,int ms){
    int got=0;int64_t end=esp_timer_get_time()+ms*1000LL;
    while(got<length){
        REQUIRE(esp_timer_get_time()<end);
        int n=uart_read_bytes(id,p+got,length-got,pdMS_TO_TICKS(10));
        REQUIRE(n>=0);got+=n;
    }
}
static void receive_ctrl(int id,uint8_t *p,int want_type,int ms){
    ctrl_sync_t sync={0};
    int64_t end=esp_timer_get_time()+ms*1000LL;
    for(;;){
        REQUIRE(esp_timer_get_time()<end);
        uint8_t b=0;
        int n=uart_read_bytes(id,&b,1,pdMS_TO_TICKS(10));
        REQUIRE(n>=0);
        if(!n)continue;
        int rc=ctrl_feed(&sync,b,want_type,p);
        REQUIRE(rc>=0);
        if(rc>0)return;
    }
}
static void transmit(int id,uint8_t *p,int n){REQUIRE(uart_write_bytes(id,p,n)==n);}
static void check_link(void){
    // PGOOD also covers valid charge-only inputs. Mechanical exclusion remains mandatory.
    REQUIRE(!service_conflict(cfg,usb_serial_jtag_is_connected() || !gpio_get_level(PGOOD_N)));
    REQUIRE(link_valid(master,child,gpio_get_level(ROOT),!gpio_get_level(CHILD_N)));
}
static void drdy(void *ctx){
    BaseType_t wake=pdFALSE;edge=esp_timer_get_time();
    vTaskNotifyGiveFromISR(sampler,&wake);
    if(wake)portYIELD_FROM_ISR();
}
static void sample_task(void *ctx){
    uint32_t before=0;
    for(uint32_t seq=0;;seq++){
        REQUIRE(ulTaskNotifyTake(pdTRUE,pdMS_TO_TICKS(seq?50:15000))==1);
        check_link();
        uint32_t now=edge,period=1000000/cfg.sps;
        if(seq)REQUIRE(now-before<period*3/2&&now-before>period/2);
        before=now;
        row_t row={.seq=seq};afe_read(row.raw);
        REQUIRE(xQueueSend(samples,&row,0)==pdTRUE);
    }
}
typedef struct{int n;uint8_t bytes[MAXFRAME];} packet_t;
static QueueHandle_t outbound;
static int backlog(void){return uxQueueMessagesWaiting(outbound);}
static void pause_tick(void){vTaskDelay(1);}
static void send_task(void *ctx){
    packet_t p;
    while(1){
        xQueueReceive(outbound,&p,portMAX_DELAY);
        if(!dispatch_batch(p.bytes,p.n,publish,backlog,pause_tick))radio_drops++;
    }
}
static void aggregate(void){
    uint8_t down[MAXFRAME];packet_t pkt={0};int rows=0;bool started=false;
    int count=nodes-rank, batch=cfg.radio==BLE? (nodes==1?4:2):4;
    while(true){
        row_t row;
        REQUIRE(xQueueReceive(samples,&row,pdMS_TO_TICKS(15000))==pdTRUE);
        uint8_t *dst=pkt.bytes+HDR+24*count*rows;
        int len=child?14+24*(count-1):0;
        if(child)receive(2,down,len,100);
        REQUIRE(join_row(dst,row.raw,child?down:NULL,len,count,row.seq,cfg));
        if(!master){
            transmit(1,pkt.bytes,seal(pkt.bytes,SAMPLE,count,1,row.seq,cfg));continue;
        }
        if(!started&&row.seq<4)continue;
        started=true;
        if(++rows==batch){
            pkt.n=seal(pkt.bytes,SAMPLE,count,rows,row.seq+1-rows,cfg);
            // A full radio queue drops one complete batch, preserving ADC timing.
            if(xQueueSend(outbound,&pkt,0)!=pdTRUE)queue_drops++;
            rows=0;
        }
    }
}
void app_main(void){
    gpio_set_level(REFEN,0);gpio_set_direction(REFEN,GPIO_MODE_OUTPUT);
    // Keep the converter inert through NVS, USB setup, faults and bridge mode.
    const int idle[]={RST,SCK,MOSI,CS,PTX,CTX};
    for(int i=0;i<6;++i){
        ESP_ERROR_CHECK(gpio_set_level(idle[i],i>=3));
        ESP_ERROR_CHECK(gpio_set_direction(idle[i],GPIO_MODE_OUTPUT));
    }
    gpio_set_direction(PGOOD_N,GPIO_MODE_INPUT);gpio_set_pull_mode(PGOOD_N,GPIO_PULLUP_ONLY);
    gpio_set_direction(START,GPIO_MODE_INPUT);
    ESP_ERROR_CHECK(nvs_flash_init());
    gpio_set_direction(ROOT,GPIO_MODE_INPUT);gpio_set_pull_mode(ROOT,GPIO_PULLUP_ONLY);
    gpio_set_direction(CHILD_N,GPIO_MODE_INPUT);gpio_set_pull_mode(CHILD_N,GPIO_PULLUP_ONLY);
    vTaskDelay(pdMS_TO_TICKS(100));
    master=gpio_get_level(ROOT);child=!gpio_get_level(CHILD_N);
    if(master){
        usb_serial_jtag_driver_config_t usb={.rx_buffer_size=512,.tx_buffer_size=8192};
        ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));
        settings();
        if(cfg.radio==BRIDGE){
            REQUIRE(bridge_link_valid(master,child,gpio_get_level(ROOT),!gpio_get_level(CHILD_N)));
            usb_serial_jtag_wait_tx_done(pdMS_TO_TICKS(100));
            radio_init(BRIDGE);return;
        }
        check_link();
        gpio_set_level(START,0);gpio_set_direction(START,GPIO_MODE_OUTPUT);
    }else check_link();
    if(child)port(2,CTX,CRX,4000000);
    uint8_t msg[14];
    if(!master){
        port(1,PTX,PRX,4000000);
        receive_ctrl(1,msg,ARM,20000);
        rank=msg[3];REQUIRE(rank>0&&rank<8&&msg[4]==0);
        cfg.sps=250*msg[5];cfg.gain=msg[6];cfg.mux=msg[7];
    }
    check_link();active=true;afe_init(cfg,master);nodes=rank+1;
    if(child){
        REQUIRE(nodes<8);
        transmit(2,msg,seal(msg,ARM,nodes,0,0,cfg));
        receive_ctrl(2,msg,READY,16000);
        REQUIRE(msg[3]>nodes&&msg[4]==0&&msg[5]==cfg.sps/250&&msg[6]==cfg.gain&&msg[7]==cfg.mux);
        nodes=msg[3];
    }
    if(master){
        REQUIRE(root_ready(cfg,nodes));
        radio_init(cfg.radio);
        outbound=xQueueCreate(12,sizeof(packet_t));REQUIRE(outbound);
        REQUIRE(xTaskCreatePinnedToCore(send_task,"tx",4608,NULL,10,NULL,0)==pdPASS);
    }
    samples=xQueueCreate(32,sizeof(row_t));REQUIRE(samples);
    REQUIRE(xTaskCreatePinnedToCore(sample_task,"adc",4096,NULL,22,&sampler,1)==pdPASS);
    check_link();
    afe_arm(cfg.mux==0,master);
    check_link();
    gpio_set_direction(DRDY,GPIO_MODE_INPUT);gpio_set_intr_type(DRDY,GPIO_INTR_NEGEDGE);
    ESP_ERROR_CHECK(gpio_install_isr_service(0));ESP_ERROR_CHECK(gpio_isr_handler_add(DRDY,drdy,NULL));
    if(!master)transmit(1,msg,seal(msg,READY,nodes,0,0,cfg));
    else{
        char line[40];snprintf(line,sizeof(line),"ARM %d nodes %u SPS\n",nodes,cfg.sps);
        console(line);check_link();gpio_set_level(START,1);
    }
    vTaskPrioritySet(NULL,16);aggregate();
}
