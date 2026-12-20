/* Only invoked from the immutable, verified merged site table. Already-
 * supported extra sites retain the Z8 rule. No scene learning or history.
 * A bright neighbourhood tapers back to the original 2048 threshold. */
#ifndef X2V_SOFT_KNOWN
#define X2V_SOFT_KNOWN
#include "shadow.h"
static inline unsigned soft_weight(uint32_t site,unsigned v,unsigned hi,unsigned iso){
    if(v>=hi+X2V_DPC_EXCESS)return 1024;
    if(v<=hi+512u || hi>2048u || iso<800 || iso>409600)return 0;
    unsigned delta=v-hi;
    if(shadow_known(site))return hi>1024?0:(delta<1536?delta-512:1024);
    if(iso<=3200u || hi>=2048u)return 0;
    unsigned dark=hi<=768?1024:((2048-hi)*4u+2)/5u;
    unsigned strength=iso>=6400?dark:(dark*(iso-3200u)+1600u)/3200u;
    // At maximum strength a 512-code excess is retained. Only an
    // increasingly isolated defect is blended back into the colour plane.
    unsigned w=delta-512u;
    if(w>1024)w=1024;
    return (w*strength+512u)>>10;
}
static inline uint16_t soft_apply(unsigned v,unsigned target,unsigned w){
    return (uint16_t)(((1024u-w)*v+w*target+512u)>>10);
}
#endif
