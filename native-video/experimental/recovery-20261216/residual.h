/* G50 / 16-bit lanes only. Re-express the exact Q15 affine transform
 * y = clamp16(x + floor((k*x - B + 16384) / 32768)), k=gain-32768.
 * Shift the rounding breakpoint onto a signed multiply rounded directly to
 * 16 bits. If x-n wraps on reinterpretation add 2*k to the quotient.
 * No assumptions about low sensor bits. The fallback handles any unproved
 * parameter set (including unexpected clipping/white-level metadata). */
#ifndef X2V_RESIDUAL_50
#define X2V_RESIDUAL_50
#include <arm_neon.h>
#include <stdint.h>
struct delta50 {
    uint16x8_t offset, last;
    int16x8_t step, low, high;
};
static inline int make_delta50(struct delta50 *p,uint32_t gain,uint32_t b) {
    if (gain<=32768 || gain>38912 || b>(1u<<29))return 0;
    uint32_t k=gain-32768;
    uint32_t d=k&-k;
    /* d divides 16384. A threshold between two multiples of d can be
     * rounded upward without changing floor() at any integer sample. */
    uint32_t bias=(b+d-1)&~(d-1);
    uint32_t odd=k/d,inv=1;
    for(unsigned i=0;i<4;i++)inv*=2u-odd*inv;
    uint32_t n=(inv*(bias/d))&((32768u/d)-1u);
    int32_t diff=(int32_t)(k*n)-(int32_t)bias;
    if (diff%32768)return 0;
    int l=diff/32768,h=l+(int)(2*k);
    if(l-(int)k < -32768 || h+(int)k > 32767)return 0;
    p->offset=vdupq_n_u16((uint16_t)n);
    p->last=vdupq_n_u16((uint16_t)(32767u+n));
    p->step=vdupq_n_s16((int16_t)k);
    p->low=vdupq_n_s16((int16_t)l);
    p->high=vdupq_n_s16((int16_t)h);
    return 1;
}
static inline __attribute__((always_inline))
uint16x8_t delta50_apply(uint16x8_t x,const struct delta50 *p) {
    int16x8_t adj=vbslq_s16(vcgtq_u16(x,p->last),p->high,p->low);
    int16x8_t arg=vreinterpretq_s16_u16(vsubq_u16(x,p->offset));
#if defined(__ARM_FEATURE_QRDMX) && !defined(X2V_DELTA_NO_RDM)
    int16x8_t frac=vqrdmlahq_s16(adj,arg,p->step);
#else
    int16x8_t frac=vaddq_s16(adj,vqrdmulhq_s16(arg,p->step));
#endif
    return vsqaddq_u16(x,frac);
}
static inline __attribute__((always_inline))
void delta50_line(const uint16_t *s,uint16_t *d,int repair,const struct delta50 *p) {
    #pragma clang loop unroll_count(4)
    for(int x=0;x<3888;x+=8) {
        if(repair && !(x&31) && x+256<3888) {
            __builtin_prefetch(s+x-7936+256,0,2);
            __builtin_prefetch(s+x+7936+256,0,2);
        }
        uint16x8_t a=repair?vrhaddq_u16(vld1q_u16(s+x-7936),vld1q_u16(s+x+7936)):vld1q_u16(s+x);
        vst1q_u16(d+x,delta50_apply(a,p));
    }
}
#endif
