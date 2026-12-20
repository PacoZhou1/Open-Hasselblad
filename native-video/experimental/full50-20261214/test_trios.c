/* Compare entire frames against the scalar path, including the hist packet
 * and all DPC edge writes. Every numbered task owns separate output rows. */
#include <assert.h>
#include <inttypes.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "trios.h"
#include "row_ticket.h"
static struct x2v_nr x2v_frame_nr;
#include "input_dpc.h"
#include "dependents.h"
#include "row_dpc.h"
#include "../high-iso-20261213/dependent_rows.h"

enum{GT_N=5091,GT_H=2912};
static const struct x2v_pre_ops ops={prr_pre_black,prr_pre_rows,1};
static struct prr_pre pre;
static struct x2v_row_schedule sched;
static uint16_t raw[2946*GT_STRIDE],base[GT_H*GT_STRIDE],out[GT_H*GT_STRIDE];
static struct x2v_hist_packet a,b;
static struct x2v_dpc_patch p[GT_N],q[GT_N];
static uint32_t sites[GT_N];
static struct g50_rlut lut;
struct worker_ctx { int sample;float black; struct g50_rcount stats; };

static void *worker(void *ctx) {
    struct worker_ctx *j=ctx;
    unsigned y,z;
    while(x2v_rows_take(&sched,GT_H,&y,&z)) {
        gt_rows(&ops,&pre,raw,out,j->black,y,z,j->sample?&b:NULL);
        g50_row_apply(&lut,&pre,raw,j->black,out,sites,q,y,z,&j->stats);
    }
    return NULL;
}
static unsigned rng=601243;
static uint16_t next(void){rng=rng*1664525u+1013904223u;return rng>>16;}

static void init(void) {
    struct prr_pre_geom geom=PRR_PRE_GEOM_MODE21;
    assert(!prr_pre_init(&pre,&geom,64681,0,1));
    for(unsigned i=0;i<GT_N;i++) {
        unsigned y=2+i*2907/(GT_N-1);
        sites[i]=y*3888+2+(i*163u)%3451;
        if(i && sites[i]<=sites[i-1])sites[i]=sites[i-1]+2;
    }
    sites[GT_N-1]=2909*3888+3885;
    assert(!g50_index(&lut,sites,GT_N));
}
static void check(unsigned k,float black) {
    assert(gt_compatible(&pre));
    for(size_t i=0;i<sizeof raw/2;i++)
        raw[i]=k%3==0?next():k%3==1?4050+next()%311:(next()&0xfff0);
    for(unsigned i=0;i<GT_N;i+=5)
        raw[(32+sites[i]/GT_W)*GT_STRIDE+16+sites[i]%GT_W]=65408;
    memset(base,0x5a,sizeof base);memset(out,0x5a,sizeof out);
    const struct x2v_hist_meta m={.frame_id=1,.source_us=2,.epoch_ms=3,.sample_monotonic_ns=4};
    assert(!x2v_hist_packet_init(&a,&pre.g,pre.white,&m));
    assert(!x2v_hist_packet_init(&b,&pre.g,pre.white,&m));
    assert(x2v_fused_black(&ops,&pre,raw,&a)==x2v_fused_black(&ops,&pre,raw,&b));
    x2v_fused_rows(&ops,&pre,raw,base,black,0,GT_H,&a);
    prr_pre_rows_scalar(&pre,raw,out,black,0,GT_H);
    assert(!memcmp(base,out,sizeof base));
    memset(out,0x5a,sizeof out);
    size_t repaired=0;
    assert(!x2v_dpc_repair(base,GT_STRIDE,sizeof base/2,sites,GT_N,p,&repaired));
    x2v_refresh_dependents(base,GT_STRIDE,sizeof base/2,sites,GT_N,p,30,pre.class_first);
    pthread_t workers[4];struct worker_ctx j[4]={0};
    x2v_rows_reset(&sched);
    for(unsigned i=0;i<4;i++){
        j[i].black=black;j[i].sample=k%2;
        assert(!pthread_create(&workers[i],NULL,worker,&j[i]));
    }
    size_t changed=0,visited=0;
    for(unsigned i=0;i<4;i++){
        assert(!pthread_join(workers[i],NULL)&&!j[i].stats.rc);
        changed+=j[i].stats.changed;
        visited+=j[i].stats.visited;
    }
    assert(visited==GT_N && repaired==changed);
    g50_dependents(&pre,raw,black,out,GT_STRIDE,sites,GT_N,q);
    assert(!memcmp(base,out,sizeof base));
    if(k%2) {
        assert(x2v_hist_packet_complete(&a)&&x2v_hist_packet_complete(&b));
        assert(!memcmp(a.values,b.values,sizeof b.values));
        assert(!memcmp(a.rows,b.rows,sizeof b.rows));
        assert(!memcmp(a.ob,b.ob,sizeof b.ob));
    }
}

static uint64_t now(void){
    struct timespec t;assert(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static uint64_t timed(int which,int sample){
    uint64_t start=now();
    unsigned i,j;
    x2v_rows_reset(&sched);
    while(x2v_rows_take(&sched,GT_H,&i,&j)){
        if(!which)x2v_fused_rows(&ops,&pre,raw,base,4060.125f,i,j,sample?&a:NULL);
        else gt_rows(&ops,&pre,raw,out,4060.125f,i,j,sample?&b:NULL);
    }
    return now()-start;
}
int main(int argc,char **argv) {
    (void)argv;init();
    if(argc>1){
        for(size_t i=0;i<sizeof raw/2;i++)raw[i]=next();
        const struct x2v_hist_meta m={.frame_id=1,.source_us=2,.epoch_ms=3,.sample_monotonic_ns=4};
        assert(!x2v_hist_packet_init(&a,&pre.g,pre.white,&m));
        assert(!x2v_hist_packet_init(&b,&pre.g,pre.white,&m));
        for(int i=-6;i<60;i++){
            int sample=(i%3==0),first=i&1;
            uint64_t v[2];
            v[first]=timed(first,sample);
            v[1-first]=timed(1-first,sample);
            if(i>=0)printf("%d %" PRIu64 " %" PRIu64 "\n",sample,v[0],v[1]);
        }
        assert(!memcmp(base,out,sizeof base));
    } else {
        float blacks[]={0,1,255.5f,4096.23f,4000.72f,4321.01f,63210,65535,4020.5f,4041.125f};
        for(unsigned k=0;k<sizeof blacks/sizeof *blacks;k++)check(k,blacks[k]);
        puts("10 rasters, 4 workers: output, padding, 5091 DPC sites + dependents, hist and OB exact");
    }
    prr_pre_free(&pre);return 0;
}
