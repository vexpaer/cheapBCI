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
    for(int i=0;i<16;i++){
        bool sof=i&1, good=i&2;
        cfg.radio=(i&4)?BRIDGE:NOW; cfg.mux=(i&8)?1:0;
        assert(service_conflict(cfg,sof,good)==(i>0 && i<4));
    }
    cfg.radio=NOW;cfg.mux=1;
    int n=seal(b,SAMPLE,8,4,0,cfg);
    fails=1;
    assert(dispatch_batch(b,n,submit,depth,wait_tick)&&calls==2&&ticks==1);
    fails=2;
    assert(!dispatch_batch(b,n,submit,depth,wait_tick)&&calls==4&&ticks==2);
    queued=10;fails=1;
    assert(!dispatch_batch(b,n,submit,depth,wait_tick)&&calls==5&&ticks==2);
    seal(b,SAMPLE,8,4,12,cfg);
    assert(dispatch_batch(b,n,submit,depth,wait_tick)&&calls==6&&sequence(b)==12);
    puts("PASS 1 refusal -> retry, 2 -> drop, backlogged -> drop, next frame accepted. SOF + PGOOD guard truth table passed.");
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
    // Cold-start UART glitch fault injection on ARM and READY control frames.
    uint8_t arm[14], ready[14], got[14];
    assert(seal(arm,ARM,1,0,0,cfg)==14 && seal(ready,READY,4,0,0,cfg)==14);
    for(int t=0;t<2;t++){
        const uint8_t *want=t?ready:arm;
        const uint8_t *other=t?arm:ready;
        int wtype=t?READY:ARM;
        // 1. Clean frame
        ctrl_sync_t s={0};int rc=0;
        for(int i=0;i<14;i++)rc=ctrl_feed(&s,want[i],wtype,got);
        assert(rc==1&&memcmp(got,want,14)==0);
        // 2. Single leading 0x00 boot glitch
        s=(ctrl_sync_t){0};rc=ctrl_feed(&s,0x00,wtype,got);assert(rc==0);
        for(int i=0;i<14;i++)rc=ctrl_feed(&s,want[i],wtype,got);
        assert(rc==1&&memcmp(got,want,14)==0);
        // 3. Burst garbage + false C2 prefix + corrupt CRC frame + wrong control type + real frame
        uint8_t bad[14];memcpy(bad,want,14);bad[13]^=0x55;
        const uint8_t junk[]={0x00,0xFF,0x00,'C','2',(uint8_t)wtype,0x00,'C','2'};
        s=(ctrl_sync_t){0};
        for(size_t i=0;i<sizeof(junk);i++)assert(ctrl_feed(&s,junk[i],wtype,got)==0);
        for(int i=0;i<14;i++)assert(ctrl_feed(&s,bad[i],wtype,got)==0);
        for(int i=0;i<14;i++)assert(ctrl_feed(&s,other[i],wtype,got)==0);
        assert(ctrl_feed(&s,'C',wtype,got)==0&&ctrl_feed(&s,'2',wtype,got)==0);
        for(int i=0;i<14;i++)rc=ctrl_feed(&s,want[i],wtype,got);
        assert(rc==1&&memcmp(got,want,14)==0);
    }
    // 4. Exact resync budget boundary and overflow rejection
    ctrl_sync_t s={0};int rc=0;
    for(int i=0;i<CTRL_SYNC_LIMIT-14;i++)assert(ctrl_feed(&s,0x00,ARM,got)==0);
    for(int i=0;i<14;i++)rc=ctrl_feed(&s,arm[i],ARM,got);
    assert(rc==1&&s.seen==CTRL_SYNC_LIMIT&&memcmp(got,arm,14)==0);
    s=(ctrl_sync_t){0};
    for(int i=0;i<CTRL_SYNC_LIMIT;i++)assert(ctrl_feed(&s,0x00,ARM,got)==0);
    assert(ctrl_feed(&s,0x00,ARM,got)==-1);
    // 5. Bridge mode topology truth table (standalone unkeyed / generic S3 devkit allowed, stacked forbidden)
    for(int bits=0;bits<16;bits++){
        bool root=bits&1, child=bits&2, up=bits&4, down=bits&8;
        assert(bridge_link_valid(root,child,up,down)==(root&&!child&&up&&!down));
    }
    puts("PASS UART control-frame resync (clean, 0x00 glitch, false C2, bad CRC, wrong type, 256 B budget) and bridge truth table passed.");
}
