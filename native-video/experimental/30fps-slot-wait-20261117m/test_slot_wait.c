#define _GNU_SOURCE 1
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <stdatomic.h>
#include <pthread.h>
#include <time.h>
static unsigned waits;
static struct timespec first_deadline;
static _Atomic int waiting;
static int tracked_wait(pthread_cond_t *cv,pthread_mutex_t *mu,const struct timespec *t){
    if(!waits)first_deadline=*t;
    else assert(t->tv_sec==first_deadline.tv_sec&&t->tv_nsec==first_deadline.tv_nsec);
    waits++;atomic_store(&waiting,1);
    return pthread_cond_timedwait(cv,mu,t);
}
#define pthread_cond_timedwait tracked_wait
#include "slot_wait.h"
#undef pthread_cond_timedwait
struct fixture {uint64_t left;struct prr_enc enc;uint64_t right;struct x2v_slot_wait_stats stats;};
struct worker_arg {struct fixture *f;int release;};
static void pause_us(long us){struct timespec t={0,us*1000};nanosleep(&t,NULL);}
static void init(struct fixture *f){
    memset(f,0,sizeof *f);f->left=0x12345678abcdef01ull;f->right=0xfedcba9876543210ull;
    f->enc.cfg.frame_slots=3;
    pthread_mutex_init(&f->enc.mu,NULL);pthread_cond_init(&f->enc.cv,NULL);
    for(int i=0;i<3;i++)f->enc.fr[i].busy=1;
    waits=0;atomic_store(&waiting,0);
}
static void *worker(void *p){
    struct worker_arg *a=p;
    while(!atomic_load(&waiting))pause_us(20);
    if(a->release){
        pause_us(500);pthread_mutex_lock(&a->f->enc.mu);
        assert(a->f->enc.fr[1].busy==1);a->f->enc.fr[1].busy=0;
        pthread_cond_broadcast(&a->f->enc.cv);pthread_mutex_unlock(&a->f->enc.mu);
    }else for(int i=0;i<5;i++){
        pause_us(200);pthread_mutex_lock(&a->f->enc.mu);
        pthread_cond_broadcast(&a->f->enc.cv);pthread_mutex_unlock(&a->f->enc.mu);
    }
    return NULL;
}
static void done(struct fixture *f){
    assert(f->left==0x12345678abcdef01ull&&f->right==0xfedcba9876543210ull);
    for(int i=0;i<3;i++)assert(f->enc.fr[i].busy==1);
    assert(atomic_load(&f->stats.count)==1);
    pthread_cond_destroy(&f->enc.cv);pthread_mutex_destroy(&f->enc.mu);
}
int main(void){
    struct fixture f;pthread_t th;struct worker_arg arg={&f,1};
    init(&f);pthread_mutex_lock(&f.enc.mu);assert(!pthread_create(&th,NULL,worker,&arg));
    int slot=x2v_slot_wait_reserve_locked(&f.enc,&f.stats);pthread_mutex_unlock(&f.enc.mu);pthread_join(th,NULL);
    assert(slot==1&&atomic_load(&f.stats.recovered)==1&&atomic_load(&f.stats.timeout)==0);
    uint64_t recovered_us=atomic_load(&f.stats.max_us);done(&f);
    init(&f);pthread_mutex_lock(&f.enc.mu);slot=x2v_slot_wait_reserve_locked(&f.enc,&f.stats);pthread_mutex_unlock(&f.enc.mu);
    assert(slot==-1&&atomic_load(&f.stats.recovered)==0&&atomic_load(&f.stats.timeout)==1);
    uint64_t timeout_us=atomic_load(&f.stats.max_us);done(&f);
    init(&f);arg.release=0;pthread_mutex_lock(&f.enc.mu);assert(!pthread_create(&th,NULL,worker,&arg));
    slot=x2v_slot_wait_reserve_locked(&f.enc,&f.stats);pthread_mutex_unlock(&f.enc.mu);pthread_join(th,NULL);
    assert(slot==-1&&waits>=2&&atomic_load(&f.stats.recovered)==0&&atomic_load(&f.stats.timeout)==1);
    unsigned spurious_waits=waits;uint64_t spurious_us=atomic_load(&f.stats.max_us);done(&f);
    x2v_slot_wait_reset(&f.stats);assert(!atomic_load(&f.stats.count)&&!atomic_load(&f.stats.recovered)&&!atomic_load(&f.stats.timeout)&&!atomic_load(&f.stats.max_us));
    printf("{\"cases\":3,\"released_after_requested_us\":500,\"recovered_wall_us\":%llu,\"timeout_wall_us\":%llu,\"spurious_wall_us\":%llu,\"spurious_waits\":%u,\"single_deadline_verified\":true,\"ownership_canary\":true,\"exitcode\":0,\"hardware_called\":false}\n",(unsigned long long)recovered_us,(unsigned long long)timeout_us,(unsigned long long)spurious_us,spurious_waits);
    return 0;
}
