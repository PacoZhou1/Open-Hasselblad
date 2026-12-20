/* Known 2x-grid samples. Verify the entire output including borders; the
 * synthetic workload is not a benchmark of sensor, SSD or camera throughput. */
#include "auto6.h"
#include <stdio.h>
#include <time.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <inttypes.h>
struct trial {
    unsigned w,h,rows,emit_calls,kind;
    int dx,stop,bad;
    uint8_t phase[4];
    uint16_t *input;
    uint64_t samples,errors;
};
static unsigned field(const struct trial *t, unsigned x,unsigned y,unsigned color){
    uint32_t c=color==3?1:color;
    if(t->kind==0)return 1000u+c*30000u;
    if(t->kind==1)return 65535u;
    if(t->kind==2)return ((x*3+y*2+c*1298)%60000)+100;
    /* Green alternates at the half-pixel lattice; constant R/B means
     * interpolation error cannot hide an off-by-one on either axis. */
    return c==1?(((x*137u+y*181u)^((x+1u)*(y+9u)))&65535u):c*27513u;
}
static const uint16_t *generate(void *ctx,unsigned frame,unsigned row) {
    struct trial *t=ctx;
    assert(frame<6&&row<t->h);
    if(t->bad && frame==5 && row==1)return NULL;
    uint16_t *dst=t->input+frame*t->w;
    int sx=(int[]){0,0,2,2,1,1}[frame]*t->dx;
    unsigned sy=(unsigned[]){0,2,0,2,1,3}[frame];
    for(unsigned i=0;i<t->w;i++)
        dst[i]=(uint16_t)field(t,2*i-sx,2*row+sy,t->phase[2*(row&1)+(i&1)]);
    t->rows++;
    return dst;
}
static int verify(void *ctx,unsigned first,const uint16_t *p,size_t count) {
    struct trial *t=ctx;
    unsigned w=2*(t->w-1);
    assert(first==t->emit_calls*2&&count==2*w);
    t->emit_calls++;
    if(t->stop && first==2)return 1;
    for(unsigned y=0;y<2;y++){
        for(unsigned x=0;x<w;x++){
            unsigned color=x%2==y?1:y?2:0;
            /* The row kernel repeats support at the outer border. Only
             * classify interior R/B for the affine-ramp experiment. */
            if(t->kind==2 && color!=1 &&
               (x<2||x+2>=w||first==0||first+2>=2*(t->h-1)))continue;
            unsigned ref=field(t,x+2*(t->dx<0),first+y+2,color);
            int delta=(int)p[y*w+x]-(int)ref;
            /* Ramp: half offsets may contribute one extra sample on
             * one side; expected upper envelope is a single code. */
            t->errors+=abs(delta)>(t->kind==2?1:0);
            t->samples++;
        }
    }
    return 0;
}
static uint64_t run(unsigned w,unsigned h,unsigned phase,unsigned kind,int dx,int fault,int detail){
    struct trial t={.w=w,.h=h,.kind=kind,.dx=dx,.stop=fault==1,.bad=fault==2};
    t.input=calloc(6*w,sizeof(uint16_t));assert(t.input);
    const uint8_t rg[]={0,1,3,2};
    for(int i=0;i<4;i++)t.phase[i]=rg[i^phase];
    struct x2v_auto6 cfg={.width=w,.height=h,.dx=dx,.dy=-1,.ctx=&t,
                          .read=generate,.emit=verify};
    memcpy(cfg.plane,t.phase,4);
    if(fault==3)cfg.dy=1;
    if(fault==4)cfg.plane[3]=cfg.plane[2];
    int rc=detail?x2v_auto6_detail(&cfg):x2v_auto6_merge(&cfg);
    free(t.input);
    if(fault) {
        assert(rc==(fault==1?-4:fault==2?-3:-1));
        if(fault>2)assert(t.rows==0 && t.emit_calls==0);
        return 0;
    }
    assert(rc==0 && t.rows==6*(h-1) && t.emit_calls==h-1);
    if(t.errors)fprintf(stderr,"phase=%u dx=%d kind=%d errors=%" PRIu64 "\n",phase,dx,kind,t.errors);
    assert(!t.errors);
    return t.samples;
}
int main(int argc,char **argv) {
    for(int detail=0;detail<=1;detail++){
    uint64_t n=0;
    for(unsigned i=0;i<4;i++)for(int s=-1;s<=1;s+=2)
       for(unsigned k=0;k<4;k++)n+=run(40,28,i,k,s,0,detail);
    for(int f=1;f<=4;f++)run(16,12,0,1,1,f,detail);
    assert(!x2v_auto6_workspace(65) && !x2v_auto6_workspace(0));
    printf("%s: ",detail?"bounded":"reference");
    printf("32 scenes + 4 faults, %" PRIu64 " samples checked\n",n);
    if(argc==2 && !strcmp(argv[1],"full")){
        const clock_t t=clock();
        n=run(11656,8742,0,3,1,0,detail);
        assert(n==407505420);
        printf("full: %" PRIu64 " samples, 0 differences, %zu bytes workspace, %0.3f seconds host CPU including stimulus/verification\n",
             n,detail?x2v_auto6_detail_workspace(11656):x2v_auto6_workspace(11656),(double)(clock()-t)/CLOCKS_PER_SEC);
    }
    }
    return 0;
}
