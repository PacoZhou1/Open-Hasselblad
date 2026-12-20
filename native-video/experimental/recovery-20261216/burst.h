/* G50 only. Each batch reads all source lanes before publishing the output.
 * No pipeline pointer crosses a callback. Width = 121*32 + 16. */
#ifndef X2V_G50_BURST
#define X2V_G50_BURST
#include "centered.h"
static inline __attribute__((always_inline))
void burst_line(const uint16_t *s,uint16_t *d,int repair,uint16x4_t gain,uint32x4_t seed) {
    if (repair) {
        mid_line(s,d,1,gain,seed);
        return;
    }
    #pragma clang loop unroll(disable)
    for (int x=0; x<3872; x+=32) {
        uint16x8_t a=vld1q_u16(s+x), b=vld1q_u16(s+x+8);
        uint16x8_t c=vld1q_u16(s+x+16), e=vld1q_u16(s+x+24);
        vst1q_u16(d+x,mid_lin(a,gain,seed));
        vst1q_u16(d+x+8,mid_lin(b,gain,seed));
        vst1q_u16(d+x+16,mid_lin(c,gain,seed));
        vst1q_u16(d+x+24,mid_lin(e,gain,seed));
    }
    uint16x8_t a=vld1q_u16(s+3872),b=vld1q_u16(s+3880);
    vst1q_u16(d+3872,mid_lin(a,gain,seed));
    vst1q_u16(d+3880,mid_lin(b,gain,seed));
}
#endif
