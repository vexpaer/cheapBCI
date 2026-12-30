#include "node.h"
#include "esp_wifi.h"
#include "esp_now.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "lwip/sockets.h"
#include <fcntl.h>
#include "freertos/semphr.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "host/ble_hs.h"
#include "host/util/util.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

_Static_assert(MAXFRAME<=ESP_NOW_MAX_DATA_LEN_V2,"ESP-NOW v2 payload needed");
static int transport,udp_fd;
static struct sockaddr_in peer;
static const uint8_t broadcast[6]={255,255,255,255,255,255};
static SemaphoreHandle_t sent;
static volatile bool delivered;
static void now_sent(const uint8_t *dst,esp_now_send_status_t s){
    delivered=s==ESP_NOW_SEND_SUCCESS;xSemaphoreGive(sent);
}
typedef struct {int n;uint8_t data[MAXFRAME];} packet_t;
static QueueHandle_t incoming;
static void bridge_rx(const esp_now_recv_info_t *info,const uint8_t *data,int n){
    if(n<14||n>MAXFRAME||data[0]!='C'||data[1]!='2')return;
    // Bind the bench receiver to one sender until power cycle. No source
    // authentication is implied. Never interleave two nearby stacks.
    static uint8_t source[6];
    static bool bound=false;
    if(bound&&memcmp(info->src_addr,source,6))return;
    if(!bound){
        if(!check(data,n)||data[2]!=SAMPLE)return;
        memcpy(source,info->src_addr,6);bound=true;
    }
    packet_t p={.n=n};memcpy(p.data,data,n);
    xQueueSend(incoming,&p,0); // missing batches are observable via the sample index
}
static void bridge_output(void *ctx){
    packet_t p;
    for(;;){
        xQueueReceive(incoming,&p,portMAX_DELAY);
        if(check(p.data,p.n)&&p.data[2]==SAMPLE)usb_serial_jtag_write_bytes(p.data,p.n,pdMS_TO_TICKS(10));
    }
}
static uint16_t value_handle;
static volatile uint16_t ble_connection=BLE_HS_CONN_HANDLE_NONE;
static volatile bool notify;
static uint8_t addr_type;
static int read_info(uint16_t c,uint16_t h,struct ble_gatt_access_ctxt *ctxt,void *arg){
    return os_mbuf_append(ctxt->om,"CB2",3)?BLE_ATT_ERR_INSUFFICIENT_RES:0;
}
static const struct ble_gatt_svc_def services[]={
    {.type=BLE_GATT_SVC_TYPE_PRIMARY,.uuid=BLE_UUID16_DECLARE(0xffe0),
     .characteristics=(struct ble_gatt_chr_def[]){
       {.uuid=BLE_UUID16_DECLARE(0xffe1),.flags=BLE_GATT_CHR_F_READ|BLE_GATT_CHR_F_NOTIFY,
        .access_cb=read_info,.val_handle=&value_handle},{0}}},
    {0}};
static void advertise(void);
static int gap_event(struct ble_gap_event *ev,void *ctx){
    switch(ev->type){
    case BLE_GAP_EVENT_CONNECT:
        if(ev->connect.status)advertise();
        else ble_connection=ev->connect.conn_handle;
        break;
    case BLE_GAP_EVENT_DISCONNECT:
        notify=false;ble_connection=BLE_HS_CONN_HANDLE_NONE;advertise();break;
    case BLE_GAP_EVENT_SUBSCRIBE:
        if(ev->subscribe.attr_handle==value_handle)notify=ev->subscribe.cur_notify;
        break;
    default:break;
    }
    return 0;
}
static void advertise(void){
    struct ble_hs_adv_fields f={0};f.flags=BLE_HS_ADV_F_DISC_GEN|BLE_HS_ADV_F_BREDR_UNSUP;
    f.name=(const uint8_t*)"cheapBCI";f.name_len=8;f.name_is_complete=1;
    REQUIRE(!ble_gap_adv_set_fields(&f));
    struct ble_gap_adv_params a={.conn_mode=BLE_GAP_CONN_MODE_UND,.disc_mode=BLE_GAP_DISC_MODE_GEN};
    REQUIRE(!ble_gap_adv_start(addr_type,NULL,BLE_HS_FOREVER,&a,gap_event,NULL));
}
static void sync_ble(void){REQUIRE(!ble_hs_util_ensure_addr(0));REQUIRE(!ble_hs_id_infer_auto(0,&addr_type));advertise();}
static void host(void *arg){nimble_port_run();nimble_port_freertos_deinit();}
void radio_init(int mode){
    transport=mode;
    if(mode==BLE){
        ESP_ERROR_CHECK(nimble_port_init());ble_hs_cfg.sync_cb=sync_ble;
        ble_svc_gap_init();ble_svc_gatt_init();
        REQUIRE(!ble_svc_gap_device_name_set("cheapBCI"));
        REQUIRE(!ble_gatts_count_cfg(services));REQUIRE(!ble_gatts_add_svcs(services));
        nimble_port_freertos_init(host);return;
    }
    ESP_ERROR_CHECK(esp_netif_init());ESP_ERROR_CHECK(esp_event_loop_create_default());
    if(mode==UDP)REQUIRE(esp_netif_create_default_wifi_ap());
    wifi_init_config_t w=WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&w));ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(mode==UDP?WIFI_MODE_AP:WIFI_MODE_STA));
    if(mode==UDP){
        wifi_config_t ap={.ap={.ssid="cheapBCI-LAB",.password="CB2-bench-only",.channel=6,
                         .max_connection=1,.authmode=WIFI_AUTH_WPA2_PSK}};
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP,&ap));
    }
    ESP_ERROR_CHECK(esp_wifi_start());
    if(mode==UDP){
        udp_fd=socket(AF_INET,SOCK_DGRAM,0);REQUIRE(udp_fd>=0);
        struct sockaddr_in bind_to={.sin_family=AF_INET,.sin_port=htons(9270),.sin_addr.s_addr=INADDR_ANY};
        REQUIRE(!bind(udp_fd,(struct sockaddr*)&bind_to,sizeof(bind_to)));
        int flags=fcntl(udp_fd,F_GETFL,0);REQUIRE(!fcntl(udp_fd,F_SETFL,flags|O_NONBLOCK));return;
    }
    ESP_ERROR_CHECK(esp_wifi_set_channel(6,WIFI_SECOND_CHAN_NONE));
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));ESP_ERROR_CHECK(esp_now_init());
    if(mode==BRIDGE){
        incoming=xQueueCreate(12,sizeof(packet_t));REQUIRE(incoming);
        REQUIRE(xTaskCreate(bridge_output,"bridge",4096,NULL,12,NULL)==pdPASS);
        ESP_ERROR_CHECK(esp_now_register_recv_cb(bridge_rx));return;
    }
    sent=xSemaphoreCreateBinary();REQUIRE(sent);
    esp_now_peer_info_t p={.channel=6,.ifidx=WIFI_IF_STA};memcpy(p.peer_addr,broadcast,6);
    ESP_ERROR_CHECK(esp_now_add_peer(&p));
    esp_now_rate_config_t rate={.phymode=WIFI_PHY_MODE_11G,.rate=WIFI_PHY_RATE_24M};
    ESP_ERROR_CHECK(esp_now_set_peer_rate_config(broadcast,&rate));
    ESP_ERROR_CHECK(esp_now_register_send_cb(now_sent));
}
bool publish(const uint8_t *p,int n){
    if(transport==BLE){
        uint16_t c=ble_connection;
        if(!notify||c==BLE_HS_CONN_HANDLE_NONE||ble_att_mtu(c)<n+3)return true;
        struct os_mbuf *buf=ble_hs_mbuf_from_flat(p,n);
        return buf&&ble_gatts_notify_custom(c,value_handle,buf)==0;
    }
    if(transport==UDP){
        char req[8];struct sockaddr_in addr;socklen_t len=sizeof(addr);
        if(recvfrom(udp_fd,req,sizeof(req),0,(struct sockaddr*)&addr,&len)==4&&!memcmp(req,"CB2?",4))peer=addr;
        return !peer.sin_port||sendto(udp_fd,p,n,0,(struct sockaddr*)&peer,sizeof(peer))==n;
    }
    // Never credit a delayed callback to a later packet. A missing callback
    // leaves the old send in flight until the driver reports completion.
    static bool pending;
    if(pending && xSemaphoreTake(sent,pdMS_TO_TICKS(2))!=pdTRUE)return false;
    pending=false;
    if(esp_now_send(broadcast,p,n)!=ESP_OK)return false;
    pending=xSemaphoreTake(sent,pdMS_TO_TICKS(6))!=pdTRUE;
    return !pending&&delivered;
}
