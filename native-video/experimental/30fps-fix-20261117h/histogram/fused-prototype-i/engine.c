#define _DEFAULT_SOURCE
#include "fused_hist.h"
#include "stats_layout.h"
#include <errno.h>
#include <string.h>
#include <time.h>
static int index_of(struct x2v_hist_engine*e,struct x2v_hist_packet*p){for(unsigned i=0;i<X2V_HIST_SLOTS;i++)if(p==&e->slots[i].packet)return(int)i;return -1;}
int x2v_hist_engine_init(struct x2v_hist_engine*e,unsigned generation){
 memset(e,0,sizeof*e);
 for(unsigned i=0;i<X2V_HIST_SLOTS;i++)atomic_init(&e->slots[i].state,X2V_HIST_EMPTY);
 atomic_init(&e->next_due_ns,0);atomic_init(&e->accepting,1);atomic_init(&e->generation,generation);
 atomic_init(&e->attempts,0);atomic_init(&e->captured,0);atomic_init(&e->skipped_busy,0);atomic_init(&e->invalid,0);atomic_init(&e->stale,0);atomic_init(&e->reduced,0);
 if(!atomic_is_lock_free(&e->slots[0].state)||!atomic_is_lock_free(&e->attempts))return ENOTSUP;atomic_store(&e->generation,generation);atomic_store(&e->accepting,1);return 0;
}
int x2v_hist_due(struct x2v_hist_engine*e,int enabled,uint64_t now){
 if(!enabled||!atomic_load_explicit(&e->accepting,memory_order_acquire))return 0;
 uint64_t next=atomic_load_explicit(&e->next_due_ns,memory_order_relaxed);
 if(now<next)return 0;
 return atomic_compare_exchange_strong_explicit(&e->next_due_ns,&next,now+200000000ull,memory_order_relaxed,memory_order_relaxed);
}
struct x2v_hist_packet*x2v_hist_try_begin(struct x2v_hist_engine*e,int due,const struct prr_pre_geom*g,float white,const struct x2v_hist_meta*meta){
 if(!due||!atomic_load_explicit(&e->accepting,memory_order_acquire))return NULL;
 atomic_fetch_add_explicit(&e->attempts,1,memory_order_relaxed);
 unsigned generation=atomic_load_explicit(&e->generation,memory_order_acquire);
 for(unsigned i=0;i<X2V_HIST_SLOTS;i++){
  unsigned empty=X2V_HIST_EMPTY;
  if(!atomic_compare_exchange_strong_explicit(&e->slots[i].state,&empty,X2V_HIST_WRITING,memory_order_acquire,memory_order_relaxed))continue;
  struct x2v_hist_packet*p=&e->slots[i].packet;
  if(x2v_hist_packet_init(p,g,white,meta)){atomic_fetch_add(&e->invalid,1);atomic_store_explicit(&e->slots[i].state,X2V_HIST_EMPTY,memory_order_release);return NULL;}
  p->meta.generation=generation;
  if(!atomic_load_explicit(&e->accepting,memory_order_acquire)||generation!=atomic_load_explicit(&e->generation,memory_order_acquire)){atomic_fetch_add(&e->stale,1);atomic_store_explicit(&e->slots[i].state,X2V_HIST_EMPTY,memory_order_release);return NULL;}
  return p;
 }
 atomic_fetch_add_explicit(&e->skipped_busy,1,memory_order_relaxed);return NULL;
}
int x2v_hist_producer_finish(struct x2v_hist_engine*e,struct x2v_hist_packet*p){
 int k=index_of(e,p);if(k<0||atomic_load(&e->slots[k].state)!=X2V_HIST_WRITING)return EINVAL;
 if(!x2v_hist_packet_complete(p)){atomic_fetch_add(&e->invalid,1);atomic_store_explicit(&e->slots[k].state,X2V_HIST_EMPTY,memory_order_release);return EINVAL;}
 if(!atomic_load_explicit(&e->accepting,memory_order_acquire)||p->meta.generation!=atomic_load_explicit(&e->generation,memory_order_acquire)){atomic_fetch_add(&e->stale,1);atomic_store_explicit(&e->slots[k].state,X2V_HIST_EMPTY,memory_order_release);return ECANCELED;}
 atomic_fetch_add_explicit(&e->captured,1,memory_order_relaxed);atomic_store_explicit(&e->slots[k].state,X2V_HIST_READY,memory_order_release);return 0;
}
void x2v_hist_producer_abort(struct x2v_hist_engine*e,struct x2v_hist_packet*p){int k=index_of(e,p);if(k>=0&&atomic_load(&e->slots[k].state)==X2V_HIST_WRITING){atomic_fetch_add(&e->invalid,1);atomic_store_explicit(&e->slots[k].state,X2V_HIST_EMPTY,memory_order_release);}}
int x2v_hist_consume_one(struct x2v_hist_engine*e,struct tools_raw_stats*out,struct x2v_hist_meta*meta){
 for(unsigned i=0;i<X2V_HIST_SLOTS;i++){
  unsigned ready=X2V_HIST_READY;if(!atomic_compare_exchange_strong_explicit(&e->slots[i].state,&ready,X2V_HIST_READING,memory_order_acquire,memory_order_relaxed))continue;
  struct x2v_hist_packet*p=&e->slots[i].packet;x2v_hist_reduce(p,out);*meta=p->meta;
  int valid=atomic_load_explicit(&e->accepting,memory_order_acquire)&&meta->generation==atomic_load_explicit(&e->generation,memory_order_acquire);
  if(valid)atomic_fetch_add_explicit(&e->reduced,1,memory_order_relaxed);else atomic_fetch_add_explicit(&e->stale,1,memory_order_relaxed);
  atomic_store_explicit(&e->slots[i].state,X2V_HIST_EMPTY,memory_order_release);return valid?1:-1;
 }return 0;
}
#ifndef X2V_HIST_EXTERNAL_CONSUMER
static void*worker(void*arg){
 struct x2v_hist_engine*e=arg;struct tools_raw_stats out;struct x2v_hist_meta meta;
 while(atomic_load_explicit(&e->accepting,memory_order_acquire)){
  int rc=x2v_hist_consume_one(e,&out,&meta);
  if(rc==1&&atomic_load_explicit(&e->accepting,memory_order_acquire)&&meta.generation==atomic_load_explicit(&e->generation,memory_order_acquire)){if(e->sink)e->sink(e->sink_context,&out,&meta);}
  if(!rc){const struct timespec delay={0,5000000};nanosleep(&delay,NULL);}
 }return NULL;
}
int x2v_hist_worker_start(struct x2v_hist_engine*e,x2v_hist_sink sink,void*context){
 if(e->worker_started||!atomic_load(&e->accepting))return EBUSY;e->sink=sink;e->sink_context=context;
 pthread_attr_t attr;
 _Static_assert(sizeof attr>=40,"Bionic opaque attr writes through offset32+8");
 int rc=pthread_attr_init(&attr);if(rc)return rc;
 rc=pthread_attr_setstacksize(&attr,256u<<10);
 if(!rc)rc=pthread_create(&e->worker,&attr,worker,e);
 pthread_attr_destroy(&attr);if(!rc)e->worker_started=1;return rc;
}
#else
int x2v_hist_worker_start(struct x2v_hist_engine*e,x2v_hist_sink sink,void*context){(void)e;(void)sink;(void)context;return ENOTSUP;}
#endif
int x2v_hist_worker_stop(struct x2v_hist_engine*e){
 atomic_store_explicit(&e->accepting,0,memory_order_release);atomic_fetch_add_explicit(&e->generation,1,memory_order_acq_rel);
#ifndef X2V_HIST_EXTERNAL_CONSUMER
 if(e->worker_started){int rc=pthread_join(e->worker,NULL);if(rc)return rc;e->worker_started=0;}
#else
 if(e->worker_started)return EINVAL;
#endif
 int busy=0;for(unsigned i=0;i<X2V_HIST_SLOTS;i++){unsigned state=atomic_load_explicit(&e->slots[i].state,memory_order_acquire);if(state==X2V_HIST_READY){atomic_fetch_add(&e->stale,1);atomic_store_explicit(&e->slots[i].state,X2V_HIST_EMPTY,memory_order_release);}else if(state!=X2V_HIST_EMPTY)busy=1;}
 return busy?EBUSY:0;
}
