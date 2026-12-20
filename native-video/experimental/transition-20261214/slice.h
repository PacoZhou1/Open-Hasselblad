/* Plan on the existing, transformed encoder raster. No neighbour is ever
 * read from another lane before join. Never apply a patch before all plans
 * have been made, including the 4-row seam between adjacent tickets. */
#ifndef X2V_SLICE_DPC_H
#define X2V_SLICE_DPC_H
#include "oem_spotmap.h"
#include <string.h>
struct x2v_slice {
    uint32_t at[X2V_DPC_H+1];
    uint8_t done[X2V_DPC_H];
    size_t count;
};
static int x2v_slice_index(struct x2v_slice *s,const uint32_t *sites,size_t n) {
    s->count=0;
    if(!n||!sites||n>X2V_DPC_MAX_SITES)return -1;
    unsigned k=0;
    for(unsigned y=0;y<X2V_DPC_H;++y) {
        s->at[y]=k;
        while(k<n && sites[k]/X2V_DPC_W==y) {
            unsigned x=sites[k]%X2V_DPC_W;
            if(x<2 || x>=X2V_DPC_W-2 || y<2 || y>=X2V_DPC_H-2 ||
               (k && sites[k]<=sites[k-1]))return -1;
            ++k;
        }
    }
    if(k!=n)return -1;
    s->at[X2V_DPC_H]=k;
    s->count=n;
    return 0;
}
static void x2v_slice_reset(struct x2v_slice *s) {
    memset(s->done,0,sizeof s->done);
}
static void x2v_slice_interior(struct x2v_slice *s,const uint16_t *raster,
        size_t stride,const uint32_t *sites,struct x2v_dpc_patch *plan,
        unsigned first,unsigned last) {
    if(!s->count||last>X2V_DPC_H||first>=last||last-first<=4)return;
    first+=2;last-=2;
    unsigned i=s->at[first],n=s->at[last]-i;
    if(n && x2v_dpc_plan(raster,stride,stride*X2V_DPC_H,sites+i,n,plan+i))return;
    memset(s->done+first,1,last-first);
}
static int x2v_slice_finish(struct x2v_slice *s,uint16_t *raster,size_t stride,
        const uint32_t *sites,size_t count,struct x2v_dpc_patch *plan,size_t *changed) {
    if(!s->count || s->count!=count)
        return x2v_dpc_repair(raster,stride,stride*X2V_DPC_H,sites,count,plan,changed);
    unsigned y=0;
    while(y<X2V_DPC_H) {
        if(s->done[y]){++y;continue;}
        unsigned i=s->at[y];
        do {++y;} while(y<X2V_DPC_H && !s->done[y]);
        unsigned n=s->at[y]-i;
        if(n && x2v_dpc_plan(raster,stride,stride*X2V_DPC_H,sites+i,n,plan+i))return -1;
    }
    *changed=0;
    for(size_t i=0;i<count;i++)if(plan[i].armed) {
        const unsigned pos=sites[i];
        raster[(pos/X2V_DPC_W)*stride+pos%X2V_DPC_W]=plan[i].value;
        ++*changed;
    }
    return 0;
}
#endif
