/* Host harness only. The synthetic callbacks below are not device readings. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdio.h>
#include <fcntl.h>
#include <time.h>
#include <sys/stat.h>
#include <unistd.h>
#include <errno.h>
#include <stdatomic.h>
#include <pthread.h>
#include "prr_pre.h"
#include "oem_spotmap.h"
#include "prr_camera_meta.h"
#define MON_TEST 1
#define MON_STEP 2
#define MON_ROOT "out"
#define MON_RUN  "run"
#define MON_LIVE "live"
#define MON_RATE "24"
#define ST_IDLE 1
static struct { _Atomic int state,recording,pv_seen,in_flight; } S;
static _Atomic int released;
static int isp_view=1;
static uint64_t mon_test_uptime=500;
static uint64_t now_ns(void) {
    struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);
    return (uint64_t)ts.tv_sec*1000000000u+ts.tv_nsec;
}
static uint32_t u32(const void *p,size_t off) {uint32_t x;memcpy(&x,(const char*)p+off,4);return x;}
static uint64_t u64(const void *p,size_t off) {uint64_t x;memcpy(&x,(const char*)p+off,8);return x;}
static _Atomic size_t preview_count;
static uint32_t dpc_sites[X2V_DPC_MAX_SITES];
/* No local weak-site map in this replay. Exercise the 5,091 OEM sites. */
static inline unsigned soft_weight(unsigned k,unsigned a,unsigned b,unsigned iso){
    (void)k;(void)iso;return a>=b+X2V_DPC_EXCESS?1024:0;
}
static inline uint16_t soft_apply(unsigned a,unsigned b,unsigned w){
    return ((1024-w)*a+w*b+512)>>10;
}
static struct {float matrix[9];} default_meta;
static int fake_fault,fake_calls;
static float fake_gain;
static struct prr_camera_meta fake_cam;
static _Atomic uint64_t preview_gain_at;
static int x2v_preview_exposure_read(float *gain){*gain=fake_gain;return fake_fault==2;}
int x2v_capture_camera_meta(struct prr_camera_meta *camera){
    *camera=fake_cam;
    if(fake_fault==3 && fake_calls++>0) camera->red+=.5f;
    return fake_fault==1;
}
static float preview_gain_for_frame(int *valid){
    *valid=fake_fault!=4;return fake_gain+(fake_fault==5?1.f:0.f);
}
#define pthread_setname_np(t,s) ((void)(s))
#define setpriority(a,b,c) (0)
#include "device.inc"

int host_init(const uint32_t *sites,unsigned n) {
    if(!n||n>X2V_DPC_MAX_SITES)return 0;
    memcpy(dpc_sites,sites,n*sizeof *sites);
    S.state=ST_IDLE;S.pv_seen=2;S.in_flight=1;preview_count=n;
    return 1;
}
uint64_t host_now(void){return mon_wall();}
int host_tick(void){return mon_tick(72);}
/* Host-only trace: distinguish starvation, expiry and outstanding image slots. */
uint64_t host_trace(int i) {
    uint64_t fields[]={atomic_load(&mon_cut_ms),atomic_load(&mon_ring.epoch),mon_out.lease,
        mon_out.serial,mon_out.acked,mon_out.live[0],mon_out.live[1],mon_out.live[2],
        atomic_load(&mon_permit_us),now_ns()/1000};
    return i<0 || (size_t)i>=sizeof(fields)/sizeof(*fields) ? 0 : fields[i];
}
int host_gate(void){return mon_available();}
int host_renew(uint64_t before) {
    uint64_t lease=0;
    return mon_check(72,before,&lease) && lease==atomic_load(&mon_ring.epoch);
}
void host_cut(void){mon_quiet();}
void host_resume(void){mon_resume();}
int host_idle(int state){S.state=state;return mon_idle();}
size_t host_bytes(void){return sizeof mon_ring+sizeof mon_work+sizeof mon_pair+sizeof mon_gain_rgb+sizeof mon_curve;}

/* Replay the Bayer decoded from the original MOV, with its own packet's 12
 * floats. Skip sensor correction: PRR samples already contain it. */
int host_offer(const uint16_t *raw,const float *metadata,unsigned id,uint64_t source,unsigned old_ms){
    if(!mon_available())return 0;
    uint64_t stamp=now_ns()/1000;
    struct lw_cell *c=NULL;
    for(int i=0;i<2;i++){
        unsigned z=LW_FREE;
        if(atomic_compare_exchange_strong(&mon_ring.cells[i].state,&z,LW_FILLING)){c=&mon_ring.cells[i];break;}
    }
    if(!c)return 0;
    c->stamp=(struct lw_ticket){.epoch=atomic_load(&mon_ring.epoch),.id=id,.source_us=source,
        .monotonic_us=stamp-old_ms*1000,.wall_ms=mon_wall()-old_ms};
    memcpy(c->stamp.m,metadata,sizeof c->stamp.m);
    for(int i=0;i<mon_H;i++)
        if(lw_sample(raw+3888u*8*i,3888,3888*8,c->phase+i*mon_W*4,mon_W*4,8))abort();
    atomic_store(&c->state,LW_READY);
    return 1;
}
int host_raster(const uint16_t *src,size_t size,uint16_t *phase,int fix,float *black){
    return mon_raster(&mon_work,src,size,dpc_sites,fix?atomic_load(&preview_count):0,
        400,phase,black,atomic_load(&mon_ring.epoch),UINT64_MAX);
}
int host_callback(const uint16_t *src,const float *m,int fail,unsigned id,uint64_t us,int good) {
    fake_fault=fail;fake_calls=0;
    fake_cam=(struct prr_camera_meta){.valid=1,.video_iso=400,.red=m[0],.blue=m[1]};
    memcpy(default_meta.matrix,m+2,sizeof default_meta.matrix);
    fake_gain=m[11];preview_gain_at=now_ns();
    uint8_t frame[192]={0};memcpy(frame+0x30,&us,8);memcpy(frame+0xb4,&id,4);
    uint64_t t=now_ns()/1000;
    struct lw_cell *c=mon_take(frame,src,3968u*2946u*2,t);
    mon_finish(c,good,t);
    return c && good && atomic_load(&c->state)==LW_READY;
}

/* Real map_copy body, with only HAL and unrelated downstream outputs stubbed. */
#define X2V_BYTES (2946u*3968u*2u)
enum {COPY_WHOLE,COPY_PACK12,COPY_VIEW,COPY_MONITOR};
static const struct {unsigned stride_px,rows;} dng_geom={3968,2946};
static unsigned counts[8],stage;
static int fail_stage;
static const uint16_t *mock_source;
static int duss_hal_mem_get_size(void *h,uint32_t *n) {
    if(!h || stage)abort();
    counts[0]++;*n=fail_stage==2?16:X2V_BYTES;return fail_stage==1?EIO:0;
}
static int duss_hal_mem_map(void *h,void **buf) {
    if(!h || stage)abort();
    counts[1]++;
    if(fail_stage==3)return EPERM;
    stage=1;*buf=fail_stage==4?NULL:(void *)mock_source;
    return 0;
}
static int duss_hal_mem_sync_ext(void *h,unsigned a,unsigned b,uint64_t size) {
    if(!h || stage!=1 || a!=1 || b || size!=X2V_BYTES)abort();
    counts[2]++;stage=2;
    return fail_stage==5?EIO:0;
}
static int duss_hal_mem_unmap(void *h) {
    if(!h || !stage)abort();
    /* Nothing from this callback may be READY before successful unmap. */
    for(int i=0;i<2;i++)if(atomic_load(&mon_ring.cells[i].state)==LW_READY)abort();
    counts[3]++;stage=0;
    return fail_stage==6?EIO:0;
}
static void dng_pack12_to(void *d,const void *p,size_t n){ (void)d;(void)p;(void)n;abort(); }
static void tools_stats_maybe(const void *p,uint64_t t) {if(p!=mock_source||!t||stage!=2)abort();counts[4]++;}
static void pv_raw_take(void *dst,const void *p){if(!dst||p!=mock_source||stage!=2)abort();counts[5]++;}
#include "borrow.inc"
int host_hal(const uint16_t *src,const float *m,int fault,unsigned id,int kind,unsigned *out){
    memset(counts,0,sizeof counts);
    fake_fault=0;fake_calls=0;
    fake_cam=(struct prr_camera_meta){.valid=1,.video_iso=400,.red=m[0],.blue=m[1]};
    memcpy(default_meta.matrix,m+2,sizeof default_meta.matrix);
    fake_gain=m[11];preview_gain_at=now_ns();
    uint8_t frame[192]={0},outbuf[1];
    uint64_t h=fault==7?0:19,us=(uint64_t)id*41667+11223344;
    memcpy(frame+0x20,&h,8);memcpy(frame+0x30,&us,8);memcpy(frame+0xb4,&id,4);
    fail_stage=fault;mock_source=src;
    atomic_store(&S.in_flight,fault==8?2:1);
    int rc=map_copy(frame,kind==COPY_VIEW?outbuf:NULL,X2V_BYTES,kind);
    if(stage)abort();
    mock_source=NULL;
    atomic_store(&S.in_flight,1);
    counts[6]=mon_available();
    for(int i=0;i<2;i++)if(atomic_load(&mon_ring.cells[i].state)==LW_READY)counts[7]++;
    memcpy(out,counts,sizeof counts);
    return rc;
}
