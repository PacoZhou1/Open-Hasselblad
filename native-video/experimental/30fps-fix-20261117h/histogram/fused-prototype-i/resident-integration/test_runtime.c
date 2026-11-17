#define _DEFAULT_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>
#include <errno.h>
#include "fused_hist.h"
#include "stats_layout.h"
#define X2V_TOOLS_RAW_STATS_H
#define LIVE_DIR "/tmp/x2v-live"
#define SENSOR_WHITE 64681.0f
#define TOOLS_FPS 30
#define MODE_PRR 1
#define MODE_DNG 2
static struct { _Atomic int recording;int mode; } S;
static _Atomic int released;
static struct prr_pre pre={.g=PRR_PRE_GEOM_MODE21};
static uint64_t fake_now=1000000000ull;
static uint64_t now_ns(void){return fake_now;}
static unsigned collect_calls;
static void tools_raw_collect(struct tools_raw_stats*out,const uint16_t*raw,const struct prr_pre_geom*g,float white,int all){(void)raw;(void)g;(void)all;collect_calls++;memset(out,0,sizeof*out);out->count[0]=out->count[2]=11102;out->count[1]=22204;out->white=white;out->high_valid=1;}
float prr_pre_black(struct prr_pre*p,const uint16_t*s){(void)p;(void)s;return 1024;}
void prr_pre_rows(const struct prr_pre*p,const uint16_t*s,uint16_t*d,float b,int f,int l){(void)p;(void)s;(void)d;(void)b;(void)f;(void)l;}
static uint32_t u32(void*p,size_t at){uint32_t x;memcpy(&x,(char*)p+at,4);return x;}
static uint64_t u64(void*p,size_t at){uint64_t x;memcpy(&x,(char*)p+at,8);return x;}
static FILE*qa_fopen(const char*path,const char*mode){const char*base=strrchr(path,'/');char mapped[4096];snprintf(mapped,sizeof mapped,"%s/%s",getenv("QA_DIR"),base?base+1:path);return fopen(mapped,mode);}
static int qa_rename(const char*a,const char*b){char p[4096],q[4096];snprintf(p,sizeof p,"%s/%s",getenv("QA_DIR"),strrchr(a,'/')+1);snprintf(q,sizeof q,"%s/%s",getenv("QA_DIR"),strrchr(b,'/')+1);return rename(p,q);}
static pthread_mutex_t pause_mu=PTHREAD_MUTEX_INITIALIZER;static pthread_cond_t pause_cv=PTHREAD_COND_INITIALIZER;static _Atomic int pause_next;static int paused,resume_old;
static int qa_trylock(pthread_mutex_t*mu){if(atomic_exchange(&pause_next,0)){pthread_mutex_lock(&pause_mu);paused=1;pthread_cond_broadcast(&pause_cv);while(!resume_old)pthread_cond_wait(&pause_cv,&pause_mu);pthread_mutex_unlock(&pause_mu);}return pthread_mutex_trylock(mu);}
static void fused_hist_consume(void);static int fused_hist_recording_active(void);static struct x2v_hist_meta tools_fused_meta;static void fused_hist_write_fields(FILE*,const struct x2v_hist_meta*);
#define fopen qa_fopen
#define rename qa_rename
#define pthread_mutex_trylock qa_trylock
#include "runtime/tools_raw_runtime.inc"
#undef pthread_mutex_trylock
#include "fused_runtime.inc"
#undef fopen
#undef rename
static pthread_mutex_t reduce_mu=PTHREAD_MUTEX_INITIALIZER;static pthread_cond_t reduce_cv=PTHREAD_COND_INITIALIZER;
static _Atomic int pause_reduce;static int reduce_entered,resume_reduce;
void qa_reduce(const struct x2v_hist_packet*p,struct tools_raw_stats*out){
 if(atomic_exchange(&pause_reduce,0)){pthread_mutex_lock(&reduce_mu);reduce_entered=1;pthread_cond_broadcast(&reduce_cv);while(!resume_reduce)pthread_cond_wait(&reduce_cv,&reduce_mu);pthread_mutex_unlock(&reduce_mu);}
 x2v_hist_reduce(p,out);
}
static void*external_consumer(void*unused){(void)unused;fused_hist_consume();return NULL;}
static unsigned checks,failed;
#define C(x) do{checks++;if(!(x)){failed++;fprintf(stderr,"FAIL runtime line%d %s\n",__LINE__,#x);}}while(0)
static void packet(uint64_t source,uint64_t mono){struct x2v_hist_meta m={.source_us=source,.epoch_ms=999000+source,.frame_id=(uint32_t)source,.sample_monotonic_ns=mono};struct x2v_hist_packet*p=x2v_hist_try_begin(&fused_hist_engine,1,&pre.g,SENSOR_WHITE,&m);C(p!=NULL);if(!p)return;for(unsigned i=0;i<p->columns*p->cell_rows*4;i++)p->values[i]=1024;for(unsigned i=0;i<p->expected_ob;i++)p->ob[i]=1024;p->nob=p->expected_ob;memset(p->rows,1,p->cell_rows*2);C(!x2v_hist_producer_finish(&fused_hist_engine,p));}
static void*old_callback(void*p){(void)p;tools_stats_maybe(NULL,200);return NULL;}
int main(void){(void)fused_pre_ops;C(!x2v_hist_engine_init(&fused_hist_engine,(unsigned)getpid()));atomic_store(&fused_hist_initialized,1);atomic_store(&tools_raw_total,2);atomic_store(&tools_stats_enabled,1);setenv("X2V_OWNED_RAW_GRAPH","bad",1);setenv("X2V_SOURCE_ADAPTER","mode21-d-30fps",1);C(fused_hist_activate()==EPERM);setenv("X2V_OWNED_RAW_GRAPH","mode21-d30",1);C(!fused_hist_activate());
 S.mode=MODE_PRR;atomic_store(&S.recording,0);atomic_store(&pause_next,1);pthread_t old;pthread_create(&old,NULL,old_callback,NULL);pthread_mutex_lock(&pause_mu);while(!paused)pthread_cond_wait(&pause_cv,&pause_mu);pthread_mutex_unlock(&pause_mu);
 atomic_store(&S.recording,1);packet(400,700000000);fused_hist_consume();C(tools_stats_ts==400&&tools_stats_seq==1);atomic_store(&S.recording,0);
 pthread_mutex_lock(&pause_mu);resume_old=1;pthread_cond_broadcast(&pause_cv);pthread_mutex_unlock(&pause_mu);pthread_join(old,NULL);C(tools_stats_ts==400&&tools_stats_seq==1&&collect_calls==0);
 S.mode=MODE_DNG;atomic_store(&S.recording,1);fake_now=2000000000ull;tools_stats_maybe(NULL,0);tools_stats_maybe(NULL,400);C(collect_calls==0&&tools_stats_seq==1);tools_stats_maybe(NULL,500);C(collect_calls==1&&tools_stats_ts==500&&tools_stats_seq==2);C(tools_fused_meta.generation==0);
 S.mode=MODE_PRR;packet(450,2100000000ull);fused_hist_consume();C(tools_stats_ts==500&&tools_stats_seq==2&&atomic_load(&fused_hist_engine.stale)==1);packet(600,2200000000ull);fused_hist_consume();C(tools_stats_ts==600&&tools_stats_seq==3);C(tools_stats_epoch==999600&&atomic_load(&tools_stats_at)==2200000000ull);C(tools_fused_meta.source_us==600&&tools_fused_meta.frame_id==600);
 fake_now=3000000000ull;unsigned char frame[256]={0};C(!fused_hist_begin(frame,fake_now));tools_stats_poll();C(collect_calls==1);fused_hist_revoke();C(!atomic_load(&fused_hist_engine.accepting));C(!fused_hist_stopped());
 /* Real external consumer paused with slot READING; a second producer owns
  * WRITING. Revoke/join consumer, observe EBUSY until producer drain, then stop. */
 C(!x2v_hist_engine_init(&fused_hist_engine,(unsigned)getpid()+100));atomic_store(&fused_hist_active,1);packet(700,3300000000ull);
 atomic_store(&pause_reduce,1);pthread_t consumer;pthread_create(&consumer,NULL,external_consumer,NULL);pthread_mutex_lock(&reduce_mu);while(!reduce_entered)pthread_cond_wait(&reduce_cv,&reduce_mu);pthread_mutex_unlock(&reduce_mu);
 struct x2v_hist_meta pending_meta={.source_us=800};struct x2v_hist_packet*pending=x2v_hist_try_begin(&fused_hist_engine,1,&pre.g,SENSOR_WHITE,&pending_meta);C(pending!=NULL);fused_hist_revoke();
 pthread_mutex_lock(&reduce_mu);resume_reduce=1;pthread_cond_broadcast(&reduce_cv);pthread_mutex_unlock(&reduce_mu);pthread_join(consumer,NULL);
 C(tools_stats_seq==3);C(fused_hist_stopped()==EBUSY);x2v_hist_producer_abort(&fused_hist_engine,pending);C(!fused_hist_stopped());
 printf("{\"checks\":%u,\"failures\":%u,\"older_sync_after_new_fused_rejected\":true,\"old_equal_zero_and_queued_old_rejected\":true,\"PRR_map_copy_dedup_and_DNG_legacy_retained\":true,\"captured_epoch_mono_preserved\":true,\"external_consumer_only\":true,\"READING_join_then_WRITING_drain_order\":true}\n",checks,failed);return failed?1:0;}
