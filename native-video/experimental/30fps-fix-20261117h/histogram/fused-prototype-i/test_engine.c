#define _DEFAULT_SOURCE
#include "fused_hist.h"
#include "stats_layout.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <time.h>
static _Atomic unsigned checks,failures;
#define CHECK(x) do{checks++;if(!(x)){failures++;fprintf(stderr,"FAIL line%d %s\n",__LINE__,#x);}}while(0)
static void complete(struct x2v_hist_packet*p){for(unsigned i=0;i<p->columns*p->cell_rows*4;i++)p->values[i]=1024;for(unsigned i=0;i<p->expected_ob;i++)p->ob[i]=1024;p->nob=p->expected_ob;memset(p->rows,1,p->cell_rows*2);}
static uint64_t ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return(uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
struct sink_state{pthread_mutex_t mu;pthread_cond_t cv;int entered,release,calls;uint32_t generation;};
static void sink(void*c,const struct tools_raw_stats*s,const struct x2v_hist_meta*m){struct sink_state*t=c;pthread_mutex_lock(&t->mu);t->entered=1;t->calls++;t->generation=m->generation;CHECK(s->count[0]==11102);pthread_cond_broadcast(&t->cv);while(!t->release)pthread_cond_wait(&t->cv,&t->mu);pthread_mutex_unlock(&t->mu);}
int main(void){struct x2v_hist_engine*e=malloc(sizeof*e);struct prr_pre_geom g=PRR_PRE_GEOM_MODE21;struct x2v_hist_meta m={.source_us=1000,.epoch_ms=2000,.frame_id=1,.sample_monotonic_ns=99},out_meta;struct tools_raw_stats stats;
 CHECK(!x2v_hist_engine_init(e,55));CHECK(!x2v_hist_due(e,0,100));CHECK(x2v_hist_due(e,1,100));CHECK(!x2v_hist_due(e,1,101));CHECK(x2v_hist_due(e,1,200000100));CHECK(!x2v_hist_try_begin(e,0,&g,64681,&m));CHECK(atomic_load(&e->attempts)==0);
 struct x2v_hist_packet*a=x2v_hist_try_begin(e,1,&g,64681,&m),*b=x2v_hist_try_begin(e,1,&g,64681,&m);CHECK(a&&b&&a!=b);
 uint64_t begin=ns();for(int i=0;i<10000;i++)CHECK(!x2v_hist_try_begin(e,1,&g,64681,&m));uint64_t busy_us=(ns()-begin)/1000;CHECK(atomic_load(&e->skipped_busy)==10000);CHECK(busy_us<1000000);
 CHECK(x2v_hist_producer_finish(e,a)==EINVAL);CHECK(atomic_load(&e->invalid)==1);complete(b);CHECK(!x2v_hist_producer_finish(e,b));CHECK(atomic_load(&e->captured)==1);
 CHECK(x2v_hist_consume_one(e,&stats,&out_meta)==1);CHECK(out_meta.generation==55&&out_meta.source_us==1000&&out_meta.sample_monotonic_ns==99);CHECK(stats.count[0]==11102&&stats.count[1]==22204&&stats.count[2]==11102);CHECK(x2v_hist_consume_one(e,&stats,&out_meta)==0);
 a=x2v_hist_try_begin(e,1,&g,64681,&m);CHECK(a);complete(a);CHECK(!x2v_hist_producer_finish(e,a));atomic_fetch_add(&e->generation,1);CHECK(x2v_hist_consume_one(e,&stats,&out_meta)==-1);CHECK(atomic_load(&e->stale)==1);
 a=x2v_hist_try_begin(e,1,&g,64681,&m);CHECK(a);begin=ns();CHECK(x2v_hist_worker_stop(e)==EBUSY);CHECK(ns()-begin<1000000000ull);CHECK(!x2v_hist_try_begin(e,1,&g,64681,&m));complete(a);CHECK(x2v_hist_producer_finish(e,a)==ECANCELED);CHECK(!x2v_hist_worker_stop(e));
 CHECK(!x2v_hist_engine_init(e,77));struct sink_state state={PTHREAD_MUTEX_INITIALIZER,PTHREAD_COND_INITIALIZER,0,0,0,0};CHECK(!x2v_hist_worker_start(e,sink,&state));
 a=x2v_hist_try_begin(e,1,&g,64681,&m);CHECK(a);complete(a);CHECK(!x2v_hist_producer_finish(e,a));pthread_mutex_lock(&state.mu);while(!state.entered)pthread_cond_wait(&state.cv,&state.mu);pthread_mutex_unlock(&state.mu);
 a=x2v_hist_try_begin(e,1,&g,64681,&m);b=x2v_hist_try_begin(e,1,&g,64681,&m);CHECK(a&&b);complete(a);complete(b);CHECK(!x2v_hist_producer_finish(e,a));CHECK(!x2v_hist_producer_finish(e,b));CHECK(!x2v_hist_try_begin(e,1,&g,64681,&m));CHECK(atomic_load(&e->skipped_busy)==1);
 pthread_mutex_lock(&state.mu);state.release=1;pthread_cond_broadcast(&state.cv);pthread_mutex_unlock(&state.mu);CHECK(!x2v_hist_worker_stop(e));unsigned calls=(unsigned)state.calls;struct timespec pause={0,10000000};nanosleep(&pause,NULL);CHECK((unsigned)state.calls==calls);CHECK(!e->worker_started);CHECK(atomic_load(&e->accepting)==0);
 CHECK(!x2v_hist_engine_init(e,88));a=x2v_hist_try_begin(e,1,&g,64681,&m);CHECK(a);x2v_hist_producer_abort(e,a);CHECK(atomic_load(&e->invalid)==1);struct prr_pre_geom bad=g;bad.width=4000;CHECK(!x2v_hist_try_begin(e,1,&bad,64681,&m));CHECK(atomic_load(&e->invalid)==2);CHECK(!x2v_hist_worker_stop(e));
 printf("{\"checks\":%u,\"failures\":%u,\"busy_try_calls\":10000,\"busy_try_elapsed_us\":%llu,\"engine_bytes\":%zu,\"packet_bytes\":%zu,\"producer_no_wait\":true,\"skips_separate_from_recording_counters\":true,\"generation_and_join_cases\":true}\n",checks,failures,(unsigned long long)busy_us,sizeof*e,sizeof*a);pthread_cond_destroy(&state.cv);pthread_mutex_destroy(&state.mu);free(e);return failures?1:0;}
