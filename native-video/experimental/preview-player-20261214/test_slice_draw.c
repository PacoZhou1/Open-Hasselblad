/* Validate the actual selected renderer with the actual worker pool. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <pthread.h>
#include <stdatomic.h>
#include "prr_view.h"
static int failures;
static int spawn(pthread_t *t,const pthread_attr_t *a,void *(*f)(void *),void *p) {
    if(failures>0) {--failures;return 11;}
    return pthread_create(t,a,f,p);
}
#define pthread_create spawn
#include "workers.h"
#undef pthread_create
struct player {
    struct prr_view view;
    struct prr_dec dec;
    int threads;
    uint8_t *rgb;
    struct x2v_worker draw[7];
};
static struct player p;
static _Atomic unsigned seen[800];
static void probe(const struct prr_view *v,const uint16_t *b,int s,uint8_t *o,int r0,int r1) {
    assert(0<=r0 && r0<r1 && r1<=v->out_h);
    for(int r=r0;r<r1;r++)assert(atomic_fetch_add(&seen[r],1)==0);
    prr_view_rows(v,b,s,o,r0,r1);
}
#define prr_view_rows probe
#include "slice_draw.inc"
#undef prr_view_rows
int main(void) {
    const int w=3888,h=2912,sp=3968;
    const size_t count=(size_t)sp*h;
    unsigned runs=0;
    uint16_t *data=malloc(count*sizeof *data);
    p.dec.stride=sp*2;
    p.dec.fva=data;
    const size_t capacity=(size_t)w*h/16*3;
    uint8_t *ref=malloc(capacity);
    p.rgb=malloc(capacity);
    assert(data&&ref&&p.rgb);
    for(size_t i=0;i<count;i++)data[i]=(uint16_t)((i*31u)^(i>>1));
    for(int scale=4;scale<=8;scale+=4) {
        struct prr_dec_meta meta={.wb_red=1.9f,.wb_blue=2.4f,.gain=1.36f};
        prr_view_setup(&p.view,&meta,w,h,scale,0);
        size_t bytes=(size_t)p.view.out_w*p.view.out_h*3;
        for(int threads=1;threads<=8;threads+=threads<4?1:4) {
            for(int f=0;f<3;f++) {
                failures=f==0?0:f==1?1:100;
                p.threads=threads;
                for(int sample=0;sample<2;sample++){
                    data[12]=(uint16_t)(sample*65000);
                    prr_view_rows(&p.view,data,p.dec.stride,ref,0,p.view.out_h);
                    memset(p.rgb,0xff,capacity);
                    render(&p);
                    for(int i=0;i<p.view.out_h;i++)assert(atomic_exchange(&seen[i],0)==1);
                    assert(!memcmp(p.rgb,ref,bytes));
                    ++runs;
                }
                for(int i=0;i<7;i++)x2v_worker_close(&p.draw[i]);
            }
        }
    }
    free(p.rgb);free(ref);free(data);
    printf("PASS %u frames including worker launch failures and reuse\n",runs);
}
