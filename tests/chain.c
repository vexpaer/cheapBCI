/* Host-only load generator. Same wire functions as ESP-IDF, no simulated RF success. */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <assert.h>
#include <time.h>
#include <stdlib.h>
#include <unistd.h>
#include <arpa/inet.h>
#include "../firmware/main/frame.h"
int main(int argc,char **argv){
    assert(argc>=4);
    int n=atoi(argv[1]), frames=atoi(argv[3]);
    config_t c={atoi(argv[2]),12,1,0,0};
    assert(n>0&&n<=8&&valid(c));
    config_t ext=c;ext.mux=0;
    assert(root_ready(c,n)&&!root_ready(ext,n));
    ext.expected=n;
    for(int i=0;i<=9;i++)assert(root_ready(ext,i)==(i==n));
    ext.radio=BLE;assert(root_ready(ext,n)==(c.sps*n<=500));
    ext.radio=BRIDGE;assert(!root_ready(ext,n));
    for(int bits=0;bits<32;bits++){
        bool root=bits&1, child=bits&2, up=bits&4, down=bits&8, key=bits&16;
        assert(link_valid(root,child,up,down,key)==(root==key&&key==up&&child==down));
    }
    assert(retryable(0,0)&&!retryable(1,0)&&!retryable(0,2));
    int fd=-1;
    struct sockaddr_in dst={0};
    struct timespec next={0};
    if(argc>4){
        fd=socket(AF_INET,SOCK_DGRAM,0);assert(fd>=0);
        dst.sin_family=AF_INET;dst.sin_port=htons(atoi(argv[4]));
        dst.sin_addr.s_addr=htonl(INADDR_LOOPBACK);clock_gettime(CLOCK_MONOTONIC,&next);
    }
    uint8_t buf[MAXFRAME]={0}, hop[MAXFRAME]={0};
    for(int i=0;i<frames;i++){
        for(int r=0;r<4;r++){
            unsigned seq=4+i*4+r;
            for(int k=n-1;k>=0;k--){
                int count=n-k;
                uint8_t local[24];
                for(int j=0;j<8;j++){
                    uint32_t v=(seq*64+k*8+j)-320000;
                    local[j*3]=v>>16;local[j*3+1]=v>>8;local[j*3+2]=v;
                }
                int length=count==1?0:14+24*(count-1);
                if(count>1&&i==0){
                    assert(!join_row(hop+HDR,local,hop,length,count,seq+1,c));
                    hop[13]^=1;
                    assert(!join_row(hop+HDR,local,hop,length,count,seq,c));
                    hop[13]^=1;
                }
                assert(join_row(hop+HDR,local,count>1?hop:NULL,length,count,seq,c));
                int size=seal(hop,SAMPLE,count,1,seq,c);
                assert(check(hop,size)&&sequence(hop)==seq);
            }
            memcpy(buf+HDR+24*n*r,hop+HDR,24*n);
        }
        int size=seal(buf,SAMPLE,n,4,4+i*4,c);
        if(fd<0){assert(fwrite(buf,1,size,stdout)==(size_t)size);continue;}
        next.tv_nsec+=4000000000L/c.sps;
        if(next.tv_nsec>=1000000000L){next.tv_nsec-=1000000000L;next.tv_sec++;}
        clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&next,NULL);
        assert(sendto(fd,buf,size,0,(struct sockaddr*)&dst,sizeof(dst))==size);
    }
}
