/* Host-only probe. Use the real per-frame draw pool, original DPC and
 * optional native HDR encoder. Input planes are injected at the HAL boundary. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include "display_dpc.h"
#include "workers.h"
#ifdef HDR
#include "hdr_frame.h"
static struct hdr_frame still;
#endif
struct player {
    struct prr_view view;
    struct prr_dec dec;
    uint8_t *rgb;
    int threads;
    struct x2v_worker draw[7];
};
/* @render@ */
static struct player p;
static uint64_t ticks(void) {
    struct timespec t;
    assert(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
void init(const uint32_t *sites,int n) {
    assert(n>0&&n<=X2V_DPC_MAX_SITES);
    display_map.count=n;
    memcpy(display_map.sites,sites,n*sizeof *sites);
    p.threads=3;
    p.dec.width=3888;p.dec.height=2912;p.dec.stride=7936;
    p.dec.frame_bytes=7936*2912;
#ifdef HDR
    x2v_motion_tables();
#endif
}
unsigned paint(uint16_t *bayer,const float *m,int scale,uint8_t *rgb,
               uint8_t *base,uint8_t *gain,int skip_dpc,uint64_t *times) {
    struct prr_dec_meta meta={.wb_red=m[0],.wb_blue=m[1],.gain=m[11],
        .width=3888,.height=2912,.sensel_range=65279};
    memcpy(meta.matrix,m+2,36);
    prr_view_setup(&p.view,&meta,3888,2912,scale,0);
    p.dec.fva=bayer;p.rgb=rgb;
#ifdef HDR
    if(base&&scale==8){
        p.view.motion_rgb=rgb;p.view.motion_base=base;p.view.motion_gain=gain;
    }
#else
    assert(!base&&!gain);
#endif
    uint64_t t=ticks();
    render(&p);
    uint64_t u=ticks();
    unsigned r=skip_dpc?0:repair_display(&p.view,&p.dec,p.rgb,&display_map);
    uint64_t v=ticks();
    times[0]=u-t;times[1]=v-u;times[2]=0;
#ifdef HDR
    if(base&&scale==4){
        _Atomic unsigned epoch=1;
        assert(!skip_dpc);
        assert(!hdr_render(&p.dec,&meta,display_map.sites,display_map.count,&still,r,&epoch,1));
        times[2]=ticks()-v;
        assert(still.ready==2&&still.repairs==r);
        memcpy(base,still.base,sizeof still.base);memcpy(gain,still.gain,sizeof still.gain);
    }
#endif
    return r;
}
unsigned repair(uint16_t *raw){
    size_t changed=0;
    assert(!x2v_dpc_repair(raw,3888,3888*2912,display_map.sites,display_map.count,display_map.plan,&changed));
    return (unsigned)changed;
}
void finish(void) {
    for(int i=0;i<7;i++) x2v_worker_close(&p.draw[i]);
}
