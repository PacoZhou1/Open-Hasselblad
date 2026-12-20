/* Compile against extracted B1 ring_write() and transformed writer branch. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <assert.h>
#include <errno.h>
#include <unistd.h>
#define DIO_ALIGN 4096u
static uint64_t RING_BYTES;
static struct { uint8_t *ring; } S;
static unsigned mode,ordinal,first,first_direct,failures,wraps;
static uint8_t *physical;
static uint64_t lo,hi;
static ssize_t emit(int fd,const void *buf,size_t n,off_t pos){
    uint64_t at=(uint64_t)pos;
    assert(lo<=at && at+n<=hi && n && at%RING_BYTES+n<=RING_BYTES);
    assert(buf==S.ring+at%RING_BYTES);
    if(at==0)first++;
    if(fd==1){
        assert(at%DIO_ALIGN==0 && n%DIO_ALIGN==0);
        if(at==0)first_direct++;
    }
    ordinal++;
    if((mode==1 && ordinal==1)||(mode==2 && fd==1)||mode==4){
        failures++;errno=mode==1?EINTR:EIO;return -1;
    }
    if(mode==3 && n>2*DIO_ALIGN)n=DIO_ALIGN;
    if(at>lo && at%RING_BYTES==0)wraps++;
    memcpy(physical+at-lo,buf,n);
    return (ssize_t)n;
}
#define pwrite emit
#include "writer.inc"
static int write_test(int direct,uint64_t from,uint64_t to){
    int ofd=2,fd=direct?1:ofd;
#include "batch.inc"
    return e;
}
static void trial(uint64_t from,uint64_t to,int direct){
    lo=from;hi=to;
    memset(physical,0xa5,hi-lo);
    ordinal=0;first=0;first_direct=0;failures=0;
    int result=write_test(direct,lo,hi);
    assert(first_direct==0);
    if(mode==4){assert(result && failures);return;}
    assert(!result);
    uint64_t size=hi-lo,off=lo%RING_BYTES;
    uint64_t a=size<RING_BYTES-off?size:RING_BYTES-off;
    assert(!memcmp(physical,S.ring+off,a));
    assert(!memcmp(physical+a,S.ring,size-a));
}
int main(int argc,char **argv){
    assert(argc==3);
    physical=malloc(8u<<20);
    assert(physical);
    unsigned batches=0,checked=0;
    for(unsigned cap=32;cap<=80;cap+=16){
        RING_BYTES=(uint64_t)cap<<20;
        S.ring=malloc(RING_BYTES);assert(S.ring);
        memset(S.ring,0x71,RING_BYTES);
        FILE *sample=fopen(argv[1],"rb");assert(sample);
        assert(fread(S.ring,1,RING_BYTES,sample)>=32u<<20);
        fclose(sample);
        /* Exact aligned batch boundaries from the saved B1 MOV size table.
           The byte oracle uses the local sample and separate wrapping tails. */
        FILE *sizes=fopen(argv[2],"rb");assert(sizes);
        uint64_t at=0,in=36;
        uint32_t bytes;
        while(fread(&bytes,sizeof bytes,1,sizes)==1){
            in+=bytes;
            uint64_t to=in&~(uint64_t)(DIO_ALIGN-1);
            assert(to>at && to-at<=(8u<<20));
            if(!at || at/RING_BYTES!=to/RING_BYTES || (batches%193)==0){
                mode=0;trial(at,to,1);checked++;
            }
            at=to;
            batches++;
        }
        fclose(sizes);
        for(mode=0;mode<=4;mode++){
            trial(0,DIO_ALIGN,1);
            trial(0,8u<<20,1);
            trial(0,8u<<20,0);
            trial(RING_BYTES-4096,RING_BYTES+65536,1);
            trial(RING_BYTES,RING_BYTES+65536,1);
        }
        free(S.ring);
    }
    free(physical);
    assert(wraps>400);
    printf("batches=%u exact_payload_checks=%u wraps=%u\n",batches,checked,wraps);
}
