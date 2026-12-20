#include "prr_enc.h"
#include <assert.h>
#include <errno.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdatomic.h>
#include <time.h>
#define PRR_HAL_BUSY (-1007)
static int syncs[3],hal,fault,hal_result;
static struct prr_enc enc;
static int objects[2];
static void g50_submit_begin(uint64_t n){(void)n;}
static void g50_sync_end(int n){(void)n;}
static void g50_hal_end(int n){(void)n;}
int duss_hal_mem_sync(void *ptr,int dir) {
    assert((dir==1||dir==2) && ptr==objects+dir-1);
    syncs[dir]++;
    return dir==fault?-1:0;
}
int duss_hal_msenc_encfrm(void *handle,void *packet) {
    assert(handle==&enc && packet==enc.fr[0].packet);
    hal++;
    return hal_result;
}
static _Atomic int waiting;
static int tracked_wait(pthread_cond_t *c,pthread_mutex_t *m,const struct timespec *ts) {
    atomic_fetch_add(&waiting,1);
    return pthread_cond_timedwait(c,m,ts);
}
#define pthread_cond_timedwait tracked_wait
#include "submit.inc"
#undef pthread_cond_timedwait
static void reset(void){
    syncs[1]=syncs[2]=hal=hal_result=fault=0;
    enc.order_head=7;enc.order_count=0;
    enc.fr[0].busy=1;enc.submitted=0;enc.busy_returns=0;
    enc.st[0].busy=enc.st[1].busy=enc.st[2].busy=1;
}
static void *sender(void *opaque) {
    int *result=opaque;
    do {
        *result=prr_enc_submit(&enc,0,111,NULL);
    } while(*result==-EAGAIN);
    return NULL;
}
static void await_wait(int count){
    struct timespec tick={.tv_nsec=50000};
    while(atomic_load(&waiting)<count)nanosleep(&tick,NULL);
}
int main(void) {
    enc.cfg.stream_slots=3;enc.cfg.frame_slots=4;
    enc.fr[0].ibuf=objects; enc.fr[0].fbuf=objects+1; enc.enc=&enc;
    assert(!pthread_mutex_init(&enc.mu,NULL)&&!pthread_cond_init(&enc.cv,NULL));
    reset();
    assert(prr_enc_submit(&enc,0,111,NULL)==-EAGAIN);
    assert(!syncs[1]&&!syncs[2]&&!hal&&enc.fr[0].busy&&!enc.order_count);
    for(int k=0;k<32;k++){
        reset();
        atomic_store(&waiting,0);
        pthread_t t;
        int rc=0;
        if(k&1)enc.st[1].busy=0;
        assert(!pthread_create(&t,NULL,sender,&rc));
        if(!(k&1)) {
            await_wait(1);
            pthread_mutex_lock(&enc.mu);
            pthread_cond_broadcast(&enc.cv); /* a different input was freed */
            pthread_mutex_unlock(&enc.mu);
            await_wait(2);
            pthread_mutex_lock(&enc.mu);
            assert(!syncs[1]&&!syncs[2]&&!hal&&enc.fr[0].busy&&!enc.order_count);
            enc.st[1].busy=0;
            pthread_cond_broadcast(&enc.cv);
            pthread_mutex_unlock(&enc.mu);
        }
        assert(!pthread_join(t,NULL) && rc==0);
        assert(hal==1 && enc.st[1].busy && enc.order_count==1 && enc.order[7]==1);
        assert(enc.submitted==1 && enc.fr[0].busy && enc.st[1].pts==111);
        assert(syncs[1]==1 && syncs[2]==1);
    }
    for(int fail=1;fail<=2;fail++) {
        reset();enc.st[0].busy=0;fault=fail;
        assert(prr_enc_submit(&enc,0,222,NULL)==-EIO);
        assert(!hal&&!enc.fr[0].busy&&!enc.st[0].busy&&!enc.order_count&&!enc.submitted);
    }
    reset();enc.st[0].busy=0;hal_result=-EAGAIN;
    assert(prr_enc_submit(&enc,0,333,NULL)==-EIO);
    assert(hal==1&&!enc.fr[0].busy&&!enc.st[0].busy&&!enc.order_count&&!enc.submitted);
    reset();enc.st[0].busy=0;hal_result=PRR_HAL_BUSY;
    assert(prr_enc_submit(&enc,0,444,NULL)==0);
    assert(hal==1&&enc.fr[0].busy&&enc.st[0].busy&&enc.order_count==1&&enc.submitted==1&&enc.busy_returns==1);
    pthread_cond_destroy(&enc.cv);
    pthread_mutex_destroy(&enc.mu);
    puts("PASS 32 submissions; no early sync on timeout/spurious wake; release, sync, rejection & accepted-busy paths");
    return 0;
}
