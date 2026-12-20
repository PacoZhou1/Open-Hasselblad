/* Host trial for C24/C25 only. All distances below are output rows,
 * not bytes. Read the real same-colour row beyond the synthetic row;
 * on these rates even columns retain their original C24/C25 samples. */
#ifndef X2V_RASTER_SOURCE
#define X2V_RASTER_SOURCE
#include <stddef.h>
#include "oem_spotmap.h"
static inline unsigned largest(unsigned a,unsigned b){return a>b?a:b;}
static inline int source_plan(const uint16_t *raster,size_t stride,size_t samples,
       const uint32_t *sites,size_t count,struct x2v_dpc_patch *plan){
    if(!raster||stride<X2V_DPC_W||samples/stride<X2V_DPC_H||count>X2V_DPC_MAX_SITES||
       (count&&(!sites||!plan)))return -1;
    for(size_t i=0;i<count;i++){
        unsigned x=sites[i]%X2V_DPC_W,y=sites[i]/X2V_DPC_W;
        if(x<2||x>=X2V_DPC_W-2||y<2||y>=X2V_DPC_H-2||(i&&sites[i]<=sites[i-1]))return -1;
        unsigned top=(x&1)&&y%6==1&&y>=4 ? 4:2;
        unsigned bot=(x&1)&&y%6==3&&y+4<X2V_DPC_H ? 4:2;
        const uint16_t *p=raster+y*stride+x,*u=raster+(y-top)*stride+x,*d=raster+(y+bot)*stride+x;
        unsigned l=p[-2],r=p[2],t=*u,b=*d;
        plan[i].armed=0;
        unsigned hi=largest(largest(l,r),largest(t,b));
        if(*p<hi+1024u)continue;
        hi=largest(hi,largest(largest(u[-2],u[2]),largest(d[-2],d[2])));
#if X2V_TRIAL_SHADOW
        if(!shadow_accept(sites[i],*p,hi,shadow_frame_iso))continue;
#else
        if(*p<hi+X2V_DPC_EXCESS)continue;
#endif
        unsigned dx=l<r?r-l:l-r,dy=t<b?b-t:t-b;
        if(top!=bot){
            unsigned vert=(t*bot+b*top+3u)/6u;
            unsigned hor=(l+r+1u)/2u;
            plan[i].value=3u*dx<2u*dy?hor:2u*dy<3u*dx?vert:(hor+vert+1u)/2u;
        }else plan[i].value=dx<dy?(l+r+1)/2:dy<dx?(t+b+1)/2:(l+r+t+b+2)/4;
        plan[i].armed=1;
    }
    return 0;
}
static inline int source_repair(uint16_t *a,size_t stride,size_t samples,
      const uint32_t *sites,size_t n,struct x2v_dpc_patch *plan,size_t *changed){
    if(!changed)return -1;
    *changed=0;
    if(source_plan(a,stride,samples,sites,n,plan))return -1;
    for(size_t i=0;i<n;i++)if(plan[i].armed){
        a[(sites[i]/X2V_DPC_W)*stride+sites[i]%X2V_DPC_W]=plan[i].value;
        ++*changed;
    }
    return 0;
}
#endif
