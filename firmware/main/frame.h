#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#define HDR 12
#define MAXFRAME (HDR+4*192+2)
enum {NOW,UDP,BLE,BRIDGE};
enum {ARM=1,READY,SAMPLE};
typedef struct { uint16_t sps; uint8_t gain,mux,radio,expected; } config_t;
// A removable battery key is the second, independent root vote.
static inline bool link_valid(bool root,bool child,bool up_open,bool down_present,bool key_present){
    return root==up_open && root==key_present && child==down_present;
}
// Standalone bridge mode never drives the AFE or stack bus, so an unkeyed board
// or generic ESP32-S3 devkit may act as USB receiver when not attached to a stack.
static inline bool bridge_link_valid(bool root,bool child,bool up_open,bool down_present){
    return root && !child && up_open && !down_present;
}
static inline bool retryable(int attempt,int backlog){
    return attempt==0 && backlog<2;
}
static inline bool service_conflict(config_t c,bool usb_sof){
    return c.mux==0 && c.radio!=BRIDGE && usb_sof;
}
// Application queue acceptance only. The radio callback cannot identify individual broadcasts.
typedef bool (*publish_fn)(const uint8_t *,int);
static inline bool dispatch_batch(const uint8_t *data,int n,publish_fn send,int (*depth)(void),void (*pause_tick)(void)){
    for(int attempt=0;!send(data,n);++attempt){
        if(!retryable(attempt,depth()))return false;
        pause_tick();
    }
    return true;
}
static inline int gainbits(int gain){
    const int list[]={1,2,4,6,8,12,24};
    for(int i=0;i<7;i++) if(list[i]==gain)return i;
    return -1;
}
static inline bool valid(config_t c){
    return (c.sps==250||c.sps==500||c.sps==1000)&&gainbits(c.gain)>=0&&
           (c.mux==0||c.mux==1||c.mux==5)&&c.radio<=BRIDGE&&c.expected<=8;
}
// An external input session needs a positive topology check before any drive.
static inline bool root_ready(config_t c,int count){
    return valid(c)&&count>=1&&count<=8&&c.radio!=BRIDGE&&
           (c.expected==count||(!c.expected&&c.mux!=0))&&
           (c.radio!=BLE||count*c.sps<=500);
}
static inline uint16_t crc16(const uint8_t *p,int n){
    uint16_t c=65535;
    while(n--){
        c^=(uint16_t)*p++<<8;
        for(int i=0;i<8;i++)c=(c&32768)?(c<<1)^0x1021:c<<1;
    }
    return c;
}
static inline int seal(uint8_t *p,int type,int nodes,int rows,uint32_t seq,config_t c){
    p[0]='C';p[1]='2';p[2]=type;p[3]=nodes;p[4]=rows;
    p[5]=c.sps/250;p[6]=c.gain;p[7]=c.mux;
    memcpy(p+8,&seq,4);
    int n=HDR+24*rows*nodes;
    uint16_t crc=crc16(p,n);
    p[n]=crc;p[n+1]=crc>>8;
    return n+2;
}
static inline bool check(const uint8_t *p,int n){
    if(n<14||n>MAXFRAME||p[0]!='C'||p[1]!='2'||p[3]<1||p[3]>8||p[4]>4)return false;
    if(p[2]<ARM||p[2]>SAMPLE||((p[2]==SAMPLE)!=(p[4]>0)))return false;
    if(n!=14+24*p[3]*p[4]||!valid((config_t){p[5]*250,p[6],p[7],0,0}))return false;
    return crc16(p,n-2)==(p[n-2]|(p[n-1]<<8));
}
// Sliding-window resynchronizer for cold-start ARM/READY UART control frames.
// Discards leading reset glitches up to CTRL_SYNC_LIMIT bytes and requires full CRC match.
#define CTRL_SYNC_LIMIT 256
typedef struct { uint8_t buf[14]; uint16_t len, seen; } ctrl_sync_t;
static inline int ctrl_feed(ctrl_sync_t *s,uint8_t byte,int want_type,uint8_t *out){
    if(s->seen>=CTRL_SYNC_LIMIT)return -1;
    s->seen++;
    if(s->len<14)s->buf[s->len++]=byte;
    else { memmove(s->buf,s->buf+1,13); s->buf[13]=byte; }
    if(s->len==14 && check(s->buf,14) && s->buf[2]==want_type){
        memcpy(out,s->buf,14);
        s->len=0;
        return 1;
    }
    return 0;
}
static inline uint32_t sequence(const uint8_t *p){
    uint32_t x; memcpy(&x,p+8,4);return x;
}
// The local node always occupies the first eight channels. Reject misaligned
// downstream data before it can enter an upstream frame.
static inline bool join_row(uint8_t *dst,const uint8_t *local,const uint8_t *child,
                            int len,int count,uint32_t seq,config_t cfg){
    if(count<1||count>8)return false;
    if(count>1){
        if(!child||!check(child,len)||child[2]!=SAMPLE||child[3]!=count-1||
           child[4]!=1||sequence(child)!=seq||child[5]!=cfg.sps/250||
           child[6]!=cfg.gain||child[7]!=cfg.mux)return false;
        memmove(dst+24,child+HDR,24*(count-1));
    }else if(child||len)return false;
    memcpy(dst,local,24);
    return true;
}
