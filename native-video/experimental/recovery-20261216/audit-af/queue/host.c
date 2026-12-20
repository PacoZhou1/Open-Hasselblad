/* No device APIs: three independent mock producers in a private directory. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <fcntl.h>
#include <stdatomic.h>
#include <unistd.h>
#include <pthread.h>
#include <sys/stat.h>
#define LIVE_DIR "."
struct g50_clock { uint64_t unused; };
static struct g50_clock g50_clocks[4096],*g50_submission;
static _Thread_local uint64_t clock_ns;
static uint64_t now_ns(void){return clock_ns;}
#include "pressure_marks.h"

static unsigned rows;
static void *produce(void *arg){
    unsigned role=(unsigned)(uintptr_t)arg;
    for(unsigned i=0;i<rows;i++){
        clock_ns=1000000000ull+20000000ull*i;
        if(role==0){
            g50_submission=i<4096?g50_clocks+i:NULL;
            gq_select(1000ull*i);
            if(i%3==2)gq_blocked();
            gq_acquired();
            gq_current=NULL;
        }else if(role==1){
            struct gq_harvest *r=gq_get(1000ull*i,clock_ns+5000000);
            if(r){
                r->wait_flags=i%3==0?5:0;
                r->ring_wait_us=i%3==0?10000:2;
                r->size=5200000;
                r->backlog_bytes=i%3==0?30000000:0;
                r->copy_us=700;
                r->release_us=50;
            }
        }else gq_disk(clock_ns,clock_ns+(i%2?1000000:9000000),5200000,5200000);
    }
    return NULL;
}
static void clip(unsigned id,unsigned count){
    gq_begin();
    rows=count;
    pthread_t th[3];
    for(unsigned i=0;i<3;i++) assert(!pthread_create(&th[i],NULL,produce,(void*)(uintptr_t)i));
    for(unsigned i=0;i<3;i++) assert(!pthread_join(th[i],NULL));
    assert(gq_save(0,1000000000ull,id,count,32u<<20)==0);
    char name[32]; snprintf(name,sizeof name,"q%u.bin",id);
    assert(!rename("g50q.bin",name));
}
int main(void){
    clip(1,2133);
    clip(2,5300);
    clip(3,4);
    clip(4,0);
    assert(!mkdir("g50q.tmp",0700));
    assert(gq_save(0,1000000000ull,5,0,32u<<20)==-1);
    assert(!rmdir("g50q.tmp"));
    clip(6,8);
    assert(gq_save(1,1000000000ull,7,0,32u<<20)==-1);
    gq_begin();
    assert(!gq_get(0,0));
    gq_select(0);
    assert(!gq_current);
    assert(gq_save(0,1000000000ull,8,0,32u<<20)==-1);
    assert(access("g50q.bin",F_OK)!=0);
}
