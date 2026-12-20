/* G50 only. The encoder's uncached surface is a write target. Compute
 * patches from the still-owned, read-only producer surface. Do NOT invalidate,
 * mutate or retain a pointer to it beyond the callback. Match the live mask,
 * reconstruction, transform and spike thresholds, including saturated sites. */
#ifndef X2V_G50_INPUT_DPC
#define X2V_G50_INPUT_DPC
#include "oem_spotmap.h"
#include "prr_pre.h"
#include <math.h>
struct x2v_g50_transform { uint32_t g,b; };
static inline struct x2v_g50_transform g50_transform(const struct prr_pre *p,float black) {
    double span=(double)p->white-black;
    if(span<1024.) span=1024.;
    double gain=floor(65279.*32768./span+.5);
    if(gain>65535.)gain=65535.;
    double bias=floor(black*gain+.5)-(double)(256<<15);
    return (struct x2v_g50_transform){(uint32_t)gain,bias>0?(uint32_t)bias:0};
}
static inline unsigned g50_sample(const uint16_t *p,int cls) {
    return cls ? ((unsigned)p[-7936]+p[7936]+1)/2 : *p;
}
static inline unsigned g50_value(unsigned v,struct x2v_g50_transform m) {
    unsigned a=v*m.g;
    a=a>m.b ? (a-m.b+16384u)>>15 : 0;
    return a<65535?a:65535;
}
static inline unsigned g50_larger(unsigned a,unsigned b){return a>b?a:b;}
#ifdef X2V_FUSED_50_NR
#include "local_mix.h"
#endif
static inline int g50_dpc(const struct prr_pre *pre,const uint16_t *src,float black,
          uint16_t *dst,size_t stride,const uint32_t *sites,size_t n,
          struct x2v_dpc_patch *plan,size_t *changed) {
    if (!changed) return -1;
    *changed=0;
    if (!src || !dst || !pre || n>X2V_DPC_MAX_SITES || (n && (!sites || !plan)) ||
        pre->g.src_stride_px!=3968 || pre->g.src_rows!=2946 || pre->g.x0!=16 || pre->g.y0!=32 ||
        pre->g.width!=3888 || pre->g.height!=2912 || pre->class_first!=5 ||
        stride!=3968 || pre->g.dst_stride_px!=3968 || !isfinite(black) || black<0 || black>65535)
        return -1;
    struct x2v_g50_transform m=g50_transform(pre,black);
    const uint16_t *base=src+32*3968+16;
    for(size_t i=0;i<n;i++) {
        if(i+12<n && sites[i+12]<3888*2912) {
            unsigned t=sites[i+12];
            const uint16_t *a=base+(t/3888)*3968+t%3888;
            __builtin_prefetch(a);
            __builtin_prefetch(a-7936);
            __builtin_prefetch(a+7936);
        }
        unsigned x=sites[i]%3888,y=sites[i]/3888;
        if(x<2||x>=3886||y<2||y>=2910||(i && sites[i-1]>=sites[i]))return -1;
        const uint16_t *p=base+y*3968+x;
        int k=y%6, c=k==5, u=k==1, d=k==3;
        unsigned v=g50_sample(p,c), l=g50_sample(p-2,c),r=g50_sample(p+2,c);
        plan[i].armed=0;
        if(v<=g50_larger(l,r))continue;
        unsigned t=g50_sample(p-7936,u),b=g50_sample(p+7936,d);
        unsigned hi=g50_larger(g50_larger(l,r),g50_larger(t,b));
        if(v<=hi)continue;
        unsigned ul=g50_sample(p-7936-2,u),ur=g50_sample(p-7936+2,u);
        unsigned dl=g50_sample(p+7936-2,d),dr=g50_sample(p+7936+2,d);
#ifdef X2V_FUSED_50_NR
        /* Each change <=78 linear input codes, gain <=2. Thus points
         * differing by <800 codes cannot hit the 2048 output threshold. */
        if(v-hi<800)continue;
        v=g50_filtered(p,c,x,v);
        l=g50_filtered(p-2,c,x-2,l);r=g50_filtered(p+2,c,x+2,r);
        t=g50_filtered(p-7936,u,x,t);b=g50_filtered(p+7936,d,x,b);
        ul=g50_filtered(p-7936-2,u,x-2,ul);ur=g50_filtered(p-7936+2,u,x+2,ur);
        dl=g50_filtered(p+7936-2,d,x-2,dl);dr=g50_filtered(p+7936+2,d,x+2,dr);
        hi=g50_larger(g50_larger(l,r),g50_larger(t,b));
#endif
        v=g50_value(v,m);
        if(v<g50_value(hi,m)+X2V_DPC_EXCESS)continue;
        if(v<g50_value(g50_larger(g50_larger(ul,ur),g50_larger(dl,dr)),m)+X2V_DPC_EXCESS)continue;
        l=g50_value(l,m);r=g50_value(r,m);t=g50_value(t,m);b=g50_value(b,m);
        unsigned dx=l<r?r-l:l-r, dy=t<b?b-t:t-b;
        plan[i].value=dx<dy?(l+r+1)/2:dy<dx?(t+b+1)/2:(l+r+t+b+2)/4;
        plan[i].armed=1;
    }
    for (size_t i=0;i<n;i++) if(plan[i].armed) {
        dst[(sites[i]/3888)*stride+sites[i]%3888]=plan[i].value;
        ++*changed;
    }
    return 0;
}
#endif
