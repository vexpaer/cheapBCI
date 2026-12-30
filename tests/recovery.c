#include <assert.h>
#include <stdio.h>
#include "../firmware/main/frame.h"
static int fails, calls, queued, ticks;
static bool submit(const uint8_t *p,int n){
    assert(check(p,n));calls++;
    if(!fails)return true;
    fails--;return false;
}
static int depth(void){return queued;}
static void wait_tick(void){ticks++;}
int main(void){
    config_t cfg={1000,12,0,NOW,8};
    uint8_t b[MAXFRAME]={0};
    assert(service_conflict(cfg,true)&&!service_conflict(cfg,false));
    cfg.radio=BRIDGE;assert(!service_conflict(cfg,true));
    cfg.radio=NOW;cfg.mux=1;assert(!service_conflict(cfg,true));
    int n=seal(b,SAMPLE,8,4,0,cfg);
    fails=1;
    assert(dispatch_batch(b,n,submit,depth,wait_tick)&&calls==2&&ticks==1);
    fails=2;
    assert(!dispatch_batch(b,n,submit,depth,wait_tick)&&calls==4&&ticks==2);
    queued=10;fails=1;
    assert(!dispatch_batch(b,n,submit,depth,wait_tick)&&calls==5&&ticks==2);
    seal(b,SAMPLE,8,4,12,cfg);
    assert(dispatch_batch(b,n,submit,depth,wait_tick)&&calls==6&&sequence(b)==12);
    puts("PASS 1 refusal -> retry, 2 -> drop, backlogged -> drop, next frame accepted. SOF guard truth table passed.");
    // Force a child out of phase by one sample and by one configuration field.
    uint8_t dst[192],local[24]={0};
    for(int nodes=2;nodes<=8;nodes++)for(int rate=250;rate<=1000;rate*=2){
        cfg.sps=rate;
        for(unsigned seq=0;seq<1000;seq++){
            int len=seal(b,SAMPLE,nodes-1,1,seq,cfg);
            assert(join_row(dst,local,b,len,nodes,seq,cfg));
            assert(!join_row(dst,local,b,len,nodes,seq+1,cfg));
            config_t wrong=cfg;wrong.gain=24;
            assert(!join_row(dst,local,b,len,nodes,seq,wrong));
        }
    }
    puts("PASS 21000 aligned rows, 21000 shifted rows rejected, 21000 mismatched gain rows rejected. No physical clock model.");
}
