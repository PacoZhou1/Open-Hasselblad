/* Only for the offline trial. A half-strength correction at delta=1024.
 * No state learned from the scene; the table was already bound to this body. */
#ifndef X2V_SOFT_KNOWN
#define X2V_SOFT_KNOWN
#include "shadow.h"
static inline unsigned soft_weight(uint32_t site,unsigned value,unsigned hi,unsigned video_iso){
    if(value>=hi+X2V_DPC_EXCESS)return 1024;
    if(value<=hi+512u || hi>1024 || video_iso<800 || video_iso>409600 || !shadow_known(site))return 0;
    unsigned w=value-hi-512;
    return w<1024?w:1024;
}
static inline uint16_t soft_apply(unsigned input,unsigned target,unsigned w){
    return (uint16_t)(((1024u-w)*input+w*target+512u)>>10);
}
#endif
