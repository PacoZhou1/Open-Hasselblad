/* Bounded collector only; no camera, codec or real files outside test cwd. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
static _Thread_local unsigned tid=7;
#define QG_TID() tid
static uint64_t g50_cpu(void){return 5000000;}
#include "witness.h"

static void *stress(void *arg) {
    tid=(unsigned)(uintptr_t)arg;
    for(unsigned j=0;j<80;j++) {
        uint64_t t=7000000000ull+j*20000000ull;
        qg_timed(QG_DISK,(struct qg_local){3,0},t,t+42000000ull,0,8388608);
    }
    return NULL;
}
int main(void) {
    struct qg_local raw={1,2718},after={1,2719},colour={1,0};
    uint64_t t=2000000000;
    qg_left(t);
    qg_arrived(after,t+24000000,t-1000000,0); /* below threshold */
    qg_arrived(after,t+52000000,t+100,0); /* prior clip */
    qg_arrived(after,t+65000000,t-1000000,1); /* overlap */
    qg_arrived(after,t+150000000,t-1000000,0);
    tid=10;
    qg_timed(QG_COLOUR_OWN,colour,t+12000000,t+19000000,0,0);
    qg_timed(QG_COLOUR_ORIGINAL,colour,t+22000000,t+40000000,0,0);
    tid=7;
    qg_timed(QG_RAW_ORIGINAL,raw,t+1000,t+148000000,4000000,0);
    tid=12;
    qg_timed(QG_DISK,colour,t+120000000,t+175000000,0,4194304);
    assert(!qg_save("tmp","one",1,t-11000000));
    atomic_fetch_add(&qg_live,1);
    assert(!qg_save("tmp","pending",1,t-11000000));
    qg_timed(QG_RAW_ORIGINAL,raw,t+190000000,t+380000000,0,0);
    atomic_fetch_sub(&qg_live,1);
    assert(!qg_save("tmp","two",2,2300000000ull)); /* late clip 1 must be ignored */
    assert(qg_save("no-dir/tmp","not-written",2,2300000000ull)==-1);
    pthread_t th[3];
    for(unsigned i=0;i<3;i++)assert(!pthread_create(th+i,NULL,stress,(void*)(uintptr_t)(i+10)));
    for(unsigned i=0;i<6;i++)assert(!qg_save("tmp","sample",3,6000000000ull));
    for(unsigned i=0;i<3;i++)assert(!pthread_join(th[i],NULL));
    assert(!qg_save("tmp","overflow",3,6000000000ull));
    printf("%u\n",(unsigned)getpid());
}
