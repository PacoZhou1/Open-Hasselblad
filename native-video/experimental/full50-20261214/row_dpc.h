/* MODE21G calibration is immutable from graph load to shutdown. Pre-index
 * each site's destination row exactly once. Independent slices own their
 * writes, read neighbours only from the source, and share no counters. */
#ifndef X2V_G50_ROW_DPC
#define X2V_G50_ROW_DPC
#include "dependents.h"
struct g50_rlut { uint32_t at[2913]; size_t n; };
struct g50_rcount {size_t changed,visited; int rc;};
static inline int g50_index(struct g50_rlut *m,const uint32_t *sites,size_t n){
    if(!m)return -1;
    m->n=0;
    if(!n||!sites||n>X2V_DPC_MAX_SITES)return -1;
    unsigned i=0;
    for(unsigned y=0;y<2912;y++){
        m->at[y]=i;
        while(i<n && sites[i]/3888==y) {
            unsigned x=sites[i]%3888;
            if(x<2||x>=3886||y<2||y>=2910||(i&&sites[i]<=sites[i-1]))return -1;
            i++;
        }
    }
    if(i!=n)return -1;
    m->at[2912]=i;
    m->n=n;
    return 0;
}
static inline void g50_row_apply(const struct g50_rlut *m,
        const struct prr_pre *pre,const uint16_t *src,float black,uint16_t *dst,
        const uint32_t *sites,struct x2v_dpc_patch *plan,
        unsigned first,unsigned last,struct g50_rcount *sum){
    if(!m->n||first>last||last>2912){sum->rc=-1;return;}
    unsigned i=m->at[first],n=m->at[last]-i;
    if(!n)return;
    size_t changed=0;
    if(g50_dpc(pre,src,black,dst,3968,sites+i,n,plan+i,&changed))sum->rc=-1;
    sum->changed+=changed;
    sum->visited+=n;
}
#endif
