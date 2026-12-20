/* Device-independent exerciser: same ticketing and real arm64 row functions.
 * Outputs compared to the sequential reference after the same final barrier. */
#include <pthread.h>
#include "row_ticket.h"
#include "row_dpc.h"
struct test_batch {
    struct g50_rlut lut;
    struct x2v_row_schedule work;
    struct prr_pre *p;
    const uint16_t *src;
    uint16_t *out;
    float black;
    const uint32_t *sites;
    struct x2v_dpc_patch *plan;
    struct g50_rcount done[4];
    unsigned coverage[4][2912];
};
struct test_job {struct test_batch *b; unsigned index;};
static void *worker(void *ctx){
    struct test_job j=*(struct test_job *)ctx;
    struct test_batch *b=j.b;
    unsigned first,last;
    while(x2v_rows_take(&b->work,2912,&first,&last)){
        assert(first<last && last<=2912);
        x2v_nr_rows(b->p,b->src,b->out,b->black,first,last,NULL,x2v_frame_nr,1);
        g50_row_apply(&b->lut,b->p,b->src,b->black,b->out,b->sites,b->plan,first,last,&b->done[j.index]);
        for(unsigned i=first;i<last;i++)b->coverage[j.index][i]++;
    }
    return NULL;
}
static void test_pool(struct prr_pre *p,const uint16_t *src,uint16_t *out,float black,
        const uint32_t *sites,size_t n,struct x2v_dpc_patch *plan,size_t target){
    struct test_batch b={.p=p,.src=src,.out=out,.black=black,.sites=sites,.plan=plan};
    uint32_t bad[]={3*3888+7,99*3888+6,99*3888+6};
    assert(g50_index(&b.lut,bad,3) && !b.lut.n);
    assert(!g50_index(&b.lut,sites,n));
    x2v_rows_reset(&b.work);
    struct test_job jobs[4];
    pthread_t workers[4];
    for(unsigned i=0;i<4;i++){
        jobs[i]=(struct test_job){&b,i};
        assert(!pthread_create(&workers[i],0,worker,&jobs[i]));
    }
    size_t count=0,touched=0;
    for(unsigned i=0;i<4;i++){
        assert(!pthread_join(workers[i],NULL));
        count+=b.done[i].visited;
        touched+=b.done[i].changed;
        assert(!b.done[i].rc);
    }
    assert(count==n && touched==target);
    for(unsigned y=0;y<2912;y++){
        unsigned a=0;
        for(unsigned j=0;j<4;j++)a+=b.coverage[j][y];
        assert(a==1);
    }
    g50_dependents(p,src,black,out,3968,sites,n,plan);
}
