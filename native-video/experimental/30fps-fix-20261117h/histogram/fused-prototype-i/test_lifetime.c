#define _DEFAULT_SOURCE
#include "fused_hist.h"
#include "stats_layout.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
int base30_init(struct prr_pre*,const struct prr_pre_geom*,float,float,int);void base30_free(struct prr_pre*);float base30_black(struct prr_pre*,const uint16_t*);void base30_rows(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int);
void x2v_hist_reference(struct tools_raw_stats*,const uint16_t*,const struct prr_pre_geom*,float,int);
struct sink_state{pthread_mutex_t mu;pthread_cond_t cv;int done,ok;struct tools_raw_stats expected;};
static void sink(void*arg,const struct tools_raw_stats*out,const struct x2v_hist_meta*meta){struct sink_state*s=arg;pthread_mutex_lock(&s->mu);s->ok=!memcmp(out,&s->expected,sizeof*out)&&meta->source_us==987654;s->done=1;pthread_cond_broadcast(&s->cv);pthread_mutex_unlock(&s->mu);}
int main(void){struct prr_pre_geom g=PRR_PRE_GEOM_MODE21;size_t bytes=(size_t)g.src_stride_px*g.src_rows*2;size_t page=(size_t)sysconf(_SC_PAGESIZE);size_t mapped=(bytes+page-1)/page*page;uint16_t*raw=mmap(NULL,mapped,PROT_READ|PROT_WRITE,MAP_ANON|MAP_PRIVATE,-1,0),*dst=malloc((size_t)g.dst_stride_px*g.height*2);if(raw==MAP_FAILED||!dst)return 3;
 for(size_t i=0;i<bytes/2;i++)raw[i]=(uint16_t)((i*69069)&65520);struct prr_pre pre;if(base30_init(&pre,&g,64681,0,1))return 4;
 struct sink_state state={PTHREAD_MUTEX_INITIALIZER,PTHREAD_COND_INITIALIZER,0,0,{0}};x2v_hist_reference(&state.expected,raw,&g,64681,1);
 struct x2v_hist_engine*e=malloc(sizeof*e);if(x2v_hist_engine_init(e,1))return 5;struct x2v_hist_meta meta={.source_us=987654,.epoch_ms=1234,.frame_id=77,.sample_monotonic_ns=123};struct x2v_hist_packet*p=x2v_hist_try_begin(e,1,&g,64681,&meta);struct x2v_pre_ops ops={base30_black,base30_rows,1};if(!p)return 6;float black=x2v_fused_black(&ops,&pre,raw,p);x2v_fused_rows(&ops,&pre,raw,dst,black,0,g.height,p);
 if(mprotect(raw,mapped,PROT_NONE)||x2v_hist_producer_finish(e,p)||x2v_hist_worker_start(e,sink,&state))return 7;
 pthread_mutex_lock(&state.mu);while(!state.done)pthread_cond_wait(&state.cv,&state.mu);pthread_mutex_unlock(&state.mu);int ok=state.ok&&!x2v_hist_worker_stop(e);munmap(raw,mapped);base30_free(&pre);free(dst);free(e);pthread_cond_destroy(&state.cv);pthread_mutex_destroy(&state.mu);
 printf("{\"raw_mapping_PROT_NONE_before_worker_start\":true,\"async_stats_full_struct_parity\":%s,\"exitcode\":%d}\n",ok?"true":"false",ok?0:1);return !ok;}
