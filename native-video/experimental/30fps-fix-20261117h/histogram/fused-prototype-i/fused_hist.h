#ifndef X2V_FUSED_HIST_H
#define X2V_FUSED_HIST_H
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
#include <pthread.h>
#include "prr_pre.h"
/* Complete definition comes from the existing tools_raw_stats.h in resident. */
struct tools_raw_stats;
#define X2V_HIST_VALUES 44408u
#define X2V_HIST_OB 7752u
#define X2V_HIST_ROWS 182u
#define X2V_HIST_SLOTS 2u
struct x2v_hist_meta { uint64_t source_us,epoch_ms; uint32_t frame_id,generation; uint64_t sample_monotonic_ns; };
/* Owned copies only: deliberately no native/source/destination pointer. */
struct x2v_hist_packet {
 uint16_t values[X2V_HIST_VALUES],ob[X2V_HIST_OB];
 unsigned columns,cell_rows,nob,expected_ob;
 _Atomic unsigned invalid;
 struct prr_pre_geom geometry;
 unsigned char rows[X2V_HIST_ROWS];
 float white;
 struct x2v_hist_meta meta;
};
struct x2v_pre_ops {
 float (*black)(struct prr_pre*,const uint16_t*);
 void (*rows)(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int);
 int class_all;
};
int x2v_hist_packet_init(struct x2v_hist_packet*,const struct prr_pre_geom*,float,const struct x2v_hist_meta*);
int x2v_hist_packet_matches(const struct x2v_hist_packet*,const struct prr_pre_geom*);
int x2v_hist_validate_pre(struct x2v_hist_packet*,const struct prr_pre*);
int x2v_hist_packet_complete(const struct x2v_hist_packet*);
void x2v_hist_reduce(const struct x2v_hist_packet*,struct tools_raw_stats*);
/* NULL packet dispatches to the supplied original, unchanged baseline object. */
float x2v_fused_black(const struct x2v_pre_ops*,struct prr_pre*,const uint16_t*,struct x2v_hist_packet*);
void x2v_fused_rows(const struct x2v_pre_ops*,const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int,struct x2v_hist_packet*);
void x2v_observed_all_rows(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int,struct x2v_hist_packet*);
void x2v_observed_class_rows(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int,struct x2v_hist_packet*);
/* Four preprocess workers write distinct row/element ranges. Caller must join
 * all of them before publishing a packet; no per-pixel atomic or mutex. */
static inline int x2v_hist_sample_row(const struct x2v_hist_packet*p,int r){return p && (r&31)<2 && (unsigned)(r/32)<p->cell_rows;}
static inline void x2v_hist_put2(struct x2v_hist_packet*p,int r,int x,uint16_t a,uint16_t b){
 size_t at=((size_t)(r/32)*p->columns+(unsigned)x/32)*4+(unsigned)(r&1)*2;
 p->values[at]=a;p->values[at+1]=b;
}
static inline void x2v_hist_mark_row(struct x2v_hist_packet*p,int r){if(x2v_hist_sample_row(p,r))p->rows[(r/32)*2+(r&1)]=1;}
enum { X2V_HIST_EMPTY, X2V_HIST_WRITING, X2V_HIST_READY, X2V_HIST_READING };
struct x2v_hist_slot { _Atomic unsigned state; struct x2v_hist_packet packet; };
typedef void (*x2v_hist_sink)(void*,const struct tools_raw_stats*,const struct x2v_hist_meta*);
struct x2v_hist_engine {
 struct x2v_hist_slot slots[X2V_HIST_SLOTS];
 _Atomic unsigned accepting,generation;
 _Atomic uint64_t next_due_ns;
 _Atomic uint64_t attempts,captured,skipped_busy,invalid,stale,reduced;
 pthread_t worker; int worker_started;
 x2v_hist_sink sink; void *sink_context;
};
/* Control thread APIs; init/start/stop must not race one another. */
int x2v_hist_engine_init(struct x2v_hist_engine*,unsigned);
int x2v_hist_worker_start(struct x2v_hist_engine*,x2v_hist_sink,void*);
/* Revoke generation, join worker, then report EBUSY while producer owns a
 * packet. Caller keeps engine storage alive and drains RAW callbacks before
 * retrying stop/free. Never called from native RAW callback or sink itself. */
int x2v_hist_worker_stop(struct x2v_hist_engine*);
/* Producer APIs: fixed CAS scan, no wait, allocation, I/O, pthread or SDK call. */
int x2v_hist_due(struct x2v_hist_engine*,int,uint64_t);
struct x2v_hist_packet *x2v_hist_try_begin(struct x2v_hist_engine*,int,const struct prr_pre_geom*,float,const struct x2v_hist_meta*);
int x2v_hist_producer_finish(struct x2v_hist_engine*,struct x2v_hist_packet*);
void x2v_hist_producer_abort(struct x2v_hist_engine*,struct x2v_hist_packet*);
/* Single consumer only, used by the worker or deterministic host harness. */
int x2v_hist_consume_one(struct x2v_hist_engine*,struct tools_raw_stats*,struct x2v_hist_meta*);
#endif
