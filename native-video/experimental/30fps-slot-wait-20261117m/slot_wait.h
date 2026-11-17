#ifndef X2V_SLOT_WAIT_H
#define X2V_SLOT_WAIT_H
#include <stdint.h>
#include <stdatomic.h>
#include <pthread.h>
#include <time.h>
#include <errno.h>
#include "prr_enc.h"
struct x2v_slot_wait_stats {
    _Atomic uint32_t count,recovered,timeout;
    _Atomic uint64_t max_us;
};
static inline uint64_t x2v_slot_wait_now_us(void){
    struct timespec t={0,0};
    if(clock_gettime(CLOCK_MONOTONIC,&t))return 0;
    return (uint64_t)t.tv_sec*1000000u+(uint64_t)t.tv_nsec/1000u;
}
/* Slow path only. Caller owns enc.mu and has just found every input busy.
 * timedwait atomically releases that mutex so frame_empty can release an
 * input. All wake sources recheck the predicate under the same mutex. The
 * absolute REALTIME deadline is computed once; clock steps and scheduling can
 * still make measured wall time exceed 2ms. No hardware call or early release. */
static inline int x2v_slot_wait_reserve_locked(struct prr_enc *e,struct x2v_slot_wait_stats *s){
    uint64_t start=x2v_slot_wait_now_us();
    atomic_fetch_add_explicit(&s->count,1,memory_order_relaxed);
    int slot=-1;
    struct timespec deadline;
    if(!clock_gettime(CLOCK_REALTIME,&deadline)){
        deadline.tv_nsec+=2000000L;
        if(deadline.tv_nsec>=1000000000L){deadline.tv_sec++;deadline.tv_nsec-=1000000000L;}
        for(;;){
            int rc=pthread_cond_timedwait(&e->cv,&e->mu,&deadline);
            /* Even ETIMEDOUT can race with a release before mutex reacquire. */
            for(int i=0;i<e->cfg.frame_slots;i++){
                if(!e->fr[i].busy){slot=i;e->fr[i].busy=1;break;}
            }
            if(slot>=0 || rc)break;
        }
    }
    uint64_t end=x2v_slot_wait_now_us(),elapsed=start&&end&&end>=start?end-start:0;
    uint64_t old=atomic_load_explicit(&s->max_us,memory_order_relaxed);
    while(old<elapsed&&!atomic_compare_exchange_weak_explicit(&s->max_us,&old,elapsed,memory_order_relaxed,memory_order_relaxed)){}
    if(slot>=0)atomic_fetch_add_explicit(&s->recovered,1,memory_order_relaxed);
    else atomic_fetch_add_explicit(&s->timeout,1,memory_order_relaxed);
    return slot;
}
static inline void x2v_slot_wait_reset(struct x2v_slot_wait_stats *s){
    atomic_store(&s->count,0);atomic_store(&s->recovered,0);
    atomic_store(&s->timeout,0);atomic_store(&s->max_us,0);
}
#endif
