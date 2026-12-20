/* Full G readout uses the same reconstructed rows as D. Keep the uncached
 * encoder surface write-only. The plan is sorted by linear site number.
 * Never infer a location from scene data; only an OEM hit can start a repair. */
#ifndef X2V_G50_DEPENDENTS
#define X2V_G50_DEPENDENTS
#include "input_dpc.h"
static inline size_t g50_dependents(const struct prr_pre *pre,const uint16_t *src,float black,
   uint16_t *dst,size_t stride,const uint32_t *sites,size_t n,const struct x2v_dpc_patch *plan){
    if(!n||!src||!pre||!dst||!sites||!plan||n>X2V_DPC_MAX_SITES||
        stride!=3968||pre->class_first!=5)return 0;
    struct x2v_g50_transform m=g50_transform(pre,black);
    const uint16_t *base=src+32*3968+16;
    size_t changes=0;
    for(size_t i=0;i<n;i++){
        if(!plan[i].armed)continue;
        int x=sites[i]%3888,y=sites[i]/3888;
        if(y%6!=1&&y%6!=3)continue;
        int dest=y%6==3?y+2:y-2;
        if(dest<2||dest>=2910)continue;
        int other=2*dest-y;
        unsigned target=(unsigned)(other*3888+x);
        size_t a=0,b=n;
        while(a<b){
            size_t mid=(a+b)>>1;
            if(sites[mid]<target)a=mid+1;else b=mid;
        }
        int patched=a<n && sites[a]==target && plan[a].armed;
        if(patched&&a<i)continue;
        uint16_t v=base[other*3968+x];
#ifdef X2V_FUSED_50_NR
        if(!patched)v=g50_filtered(base+other*3968+x,0,x,v);
#endif
        unsigned answer=((unsigned)plan[i].value+(patched?plan[a].value:g50_value(v,m))+1)>>1;
        dst[(size_t)dest*stride+x]=(uint16_t)answer;
        changes++;
    }
    return changes;
}
#endif
