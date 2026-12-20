/* Compile twice against the corresponding low/high and DPC headers.
 * The comparison holds the scheduler, output raster and WB input fixed. */
#ifndef NSITES
#define NSITES 5091
#endif
#include <assert.h>
#include <pthread.h>
#include <stddef.h>
#include "nr_rows.h"
#include "optical.h"
#include "row_ticket.h"
static struct x2v_nr x2v_frame_nr;
#include "row_dpc.h"
#ifdef CANDIDATE
#define OB_BANKS 2
#include "ob_packed.h"
#include <centered.h>
#define BLACK ob_packed
#define LOW mid_rows
#else
#define BLACK g50_black
#define LOW x2v_fused_rows
#endif

static const struct x2v_pre_ops ops={prr_pre_black,prr_pre_rows,1};
struct task{
    struct prr_pre *pre;
    const uint16_t *src;
    uint16_t *dst;
    struct x2v_hist_packet *hist;
    const uint32_t *sites;
    struct x2v_dpc_patch *plan;
    struct g50_rlut lut;
    float black;
    struct x2v_row_schedule sched;
    struct g50_rcount rc[4];
};
static struct task batch;
static void work(int id) {
    unsigned begin,end;
    struct task *p=&batch;
    struct g50_rcount sum={0};
    while(x2v_rows_take(&p->sched,2912,&begin,&end)){
        if(x2v_frame_nr.iso)
            x2v_nr_rows(p->pre,p->src,p->dst,p->black,begin,end,p->hist,x2v_frame_nr,1);
        else LOW(&ops,p->pre,p->src,p->dst,p->black,begin,end,p->hist);
        g50_row_apply(&p->lut,p->pre,p->src,p->black,p->dst,p->sites,p->plan,begin,end,&sum);
    }
    p->rc[id]=sum;
}
extern void pool_run(void (*fn)(int));

float ROUTE(struct prr_pre *pre,const uint16_t *src,uint16_t *dst,
    struct x2v_hist_packet *hist,unsigned iso,const uint32_t *sites,
    struct x2v_dpc_patch *plan,size_t *totals) {
    struct task *b=&batch;
    if(!b->lut.n)assert(!g50_index(&b->lut,sites,NSITES));
    b->pre=pre;b->src=src;b->dst=dst;b->hist=hist;b->sites=sites;b->plan=plan;
    if(hist) {
        const struct x2v_hist_meta m={.frame_id=1,.source_us=2,.epoch_ms=3,.sample_monotonic_ns=4};
        assert(!x2v_hist_packet_init(hist,&pre->g,pre->white,&m));
    }
    b->black=BLACK(pre,src,hist);
    x2v_frame_nr=x2v_nr_curve(iso,b->black);
    assert(!!x2v_frame_nr.iso==(iso>=800 && b->black>=1024 && b->black<=8192));
    x2v_rows_reset(&b->sched);
    pool_run(work);
    size_t changed=0,visited=0;
    for(int i=0;i<4;i++){
        assert(!b->rc[i].rc);
        visited+=b->rc[i].visited;changed+=b->rc[i].changed;
    }
    assert(visited==NSITES);
    totals[0]=changed;
    totals[1]=changed?g50_dependents(pre,src,b->black,dst,3968,sites,NSITES,plan):0;
    if(hist)assert(x2v_hist_packet_complete(hist));
    return b->black;
}
