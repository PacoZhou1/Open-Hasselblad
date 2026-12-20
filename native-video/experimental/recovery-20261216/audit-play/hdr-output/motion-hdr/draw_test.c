/* Shared pool, matched transform, CPU time excludes decode and filesystem. */
#include <assert.h>
#include <time.h>
#include <stdlib.h>
#include <pthread.h>
#include <stdatomic.h>
#include "display_dpc.h"
#include "workers.h"
struct player {struct prr_view view;struct prr_dec dec;uint8_t *rgb;int threads;struct x2v_worker draw[7];};
/* @workers@ */
static struct player p;
static uint8_t *plain;
static uint64_t stamp(clockid_t clk){
    struct timespec t;assert(!clock_gettime(clk,&t));
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
void start(const uint32_t *sites,int n){
    assert(n>0&&n<=X2V_DPC_MAX_SITES);
    display_map.count=n;memcpy(display_map.sites,sites,n*sizeof *sites);
    p.threads=3;p.dec.width=3888;p.dec.height=2912;p.dec.stride=7936;
    p.dec.frame_bytes=7936*2912;
    plain=malloc(486*364*3);assert(plain);
    x2v_motion_tables();
}
static unsigned paint(int hdr,uint8_t *rgb,uint8_t *base,uint8_t *gain,uint64_t *times){
    p.view.motion_rgb=hdr?rgb:NULL;
    p.view.motion_base=hdr?base:NULL;
    p.view.motion_gain=hdr?gain:NULL;
    p.rgb=hdr?rgb:plain;
    uint64_t a=stamp(CLOCK_PROCESS_CPUTIME_ID),b=stamp(CLOCK_MONOTONIC);
    render(&p);
    unsigned r=repair_display(&p.view,&p.dec,p.rgb,&display_map);
    times[hdr]=stamp(CLOCK_MONOTONIC)-b;
    times[2+hdr]=stamp(CLOCK_PROCESS_CPUTIME_ID)-a;
    return r;
}
unsigned draw(uint16_t *bayer,const float *m,uint8_t *rgb,uint8_t *base,
              uint8_t *gain,int order,uint64_t *times) {
    struct prr_dec_meta meta={.wb_red=m[0],.wb_blue=m[1],.gain=m[11]};
    memcpy(meta.matrix,m+2,36);
    prr_view_setup(&p.view,&meta,3888,2912,8,0);
    p.dec.fva=bayer;
    memset(base,0x85,486*364*3);memset(gain,0x42,486*364*3);
    unsigned n=paint(order,rgb,base,gain,times);
    unsigned v=paint(1-order,rgb,base,gain,times);
    assert(n==v&&!memcmp(plain,rgb,486*364*3));
    return n;
}
int repair(uint16_t *raw){
    size_t n=0;
    assert(!x2v_dpc_repair(raw,3888,3888*2912,display_map.sites,display_map.count,display_map.plan,&n));
    return (int)n;
}
void stop(void){
    for(int i=0;i<7;i++)x2v_worker_close(&p.draw[i]);
    free(plain);
}
