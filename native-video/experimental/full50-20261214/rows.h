/* Four independent 128-bit vectors per cache line, compact partial tail.
   No reduction in precision, parity selection or field of view. */
#ifndef X2V_G50_ROWS_H
#define X2V_G50_ROWS_H
#include <arm_neon.h>
#include <math.h>
#include "fused_hist.h"
static inline uint16x8_t g50_lin(uint16x8_t x,uint16x4_t gain,uint32x4_t offset) {
    uint32x4_t a=vqsubq_u32(vmull_u16(vget_low_u16(x),gain),offset);
    uint32x4_t b=vqsubq_u32(vmull_high_u16(x,vcombine_u16(gain,gain)),offset);
    return vqrshrn_high_n_u32(vqrshrn_n_u32(a,15),b,15);
}
static inline __attribute__((always_inline)) void g50_line(const uint16_t *s,
        uint16_t *__restrict d,ptrdiff_t two,int mix,uint16x4_t g,uint32x4_t off) {
    int x=0;
    for(;x<3888-16;x+=32){
        if(x+320<3888) {
            if(mix){
                __builtin_prefetch(s+x+320-two,0,2);
                __builtin_prefetch(s+x+320+two,0,2);
            }else __builtin_prefetch(s+x+320,0,2);
            __builtin_prefetch(d+x+320,1,2);
        }
        const uint16_t *a=mix?s+x-two:s+x;
        uint16x8_t m0=vld1q_u16(a),m1=vld1q_u16(a+8),m2=vld1q_u16(a+16),m3=vld1q_u16(a+24);
        if(mix){
            const uint16_t *b=s+x+two;
            m0=vrhaddq_u16(m0,vld1q_u16(b));
            m1=vrhaddq_u16(m1,vld1q_u16(b+8));
            m2=vrhaddq_u16(m2,vld1q_u16(b+16));
            m3=vrhaddq_u16(m3,vld1q_u16(b+24));
        }
        vst1q_u16(d+x,g50_lin(m0,g,off));
        vst1q_u16(d+x+8,g50_lin(m1,g,off));
        vst1q_u16(d+x+16,g50_lin(m2,g,off));
        vst1q_u16(d+x+24,g50_lin(m3,g,off));
    }
    for(;x<3888;x+=8){
        uint16x8_t u=mix?vrhaddq_u16(vld1q_u16(s+x-two),vld1q_u16(s+x+two)):vld1q_u16(s+x);
        vst1q_u16(d+x,g50_lin(u,g,off));
    }
}
static void g50_rows(const struct prr_pre *p,const uint16_t *src,uint16_t *dst,float black,int begin,int end) {
    if(p->g.width!=3888){prr_pre_rows(p,src,dst,black,begin,end);return;}
    double span=(double)p->white-black;
    if(span<1024.)span=1024.;
    double gain=floor(65279.*32768./span+0.5);
    if(gain>65535.)gain=65535.;
    double bias=floor(black*gain+0.5)-(double)(256<<15);
    uint16x4_t g=vdup_n_u16((uint16_t)gain);
    uint32x4_t off=vdupq_n_u32(bias>0?(uint32_t)bias:0);
    ptrdiff_t two=2*(ptrdiff_t)p->g.src_stride_px;
    for(int r=begin;r<end;r++){
        const uint16_t *s=src+(size_t)(p->g.y0+r)*p->g.src_stride_px+p->g.x0;
        uint16_t *d=dst+(size_t)r*p->g.dst_stride_px;
        if(p->class_first>=0 && r>=p->class_first && (r-p->class_first)%6==0)
            g50_line(s,d,two,1,g,off);
        else g50_line(s,d,two,0,g,off);
    }
}
#endif
