/* Native host only. Never convert these timings to camera frame rates. */
#include <stddef.h>
#include <stdint.h>
#include "nr_rows.h"
#ifndef CALL
#define CALL run
#endif
void CALL(const uint16_t *src,uint16_t *dst,unsigned iso) {
    struct prr_pre p={.g=PRR_PRE_GEOM_MODE21,.class_first=5,.white=64681.f};
    float black=4056.6566467f;
    struct x2v_nr v=x2v_nr_curve(iso,black);
    for (int r=0;r<2912;r+=32)
        x2v_nr_rows(&p,src,dst,black,r,r+32,NULL,v,1);
}
