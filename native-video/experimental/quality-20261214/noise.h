/* A light spatial operator for the encoder pre-pass, NOT the still ISP.
 * No second surface and no temporal learning. Original reconstructed samples
 * are observed before smoothing. Lower than high ISO is always pass through. */
#ifndef X2V_NR_H
#define X2V_NR_H
#include <stdint.h>
#include <arm_neon.h>
#include <math.h>
#include "fused_hist.h"
#include "noise_table.h"
struct x2v_nr { unsigned iso,base,limit,black; };
static inline unsigned x2v_nr_u(unsigned v,unsigned top){return v<top?v:top;}
static inline struct x2v_nr x2v_nr_curve(unsigned iso,float black) {
    struct x2v_nr r={0};
    if(iso<800 || iso>409600 || !isfinite(black) || black<1024.f || black>8192.f)return r;
    unsigned i=1;
    while(i+1<X2V_TABLE_N && iso>x2v_nr_table[i][0])i++;
    unsigned a=x2v_nr_table[i-1][0], b=x2v_nr_table[i][0];
    unsigned f=x2v_nr_u(iso,b)-a;
    unsigned q[2];
    for(unsigned k=0;k<2;k++)
        q[k]=((b-a-f)*x2v_nr_table[i-1][k+1]+f*x2v_nr_table[i][k+1]+(b-a)/2)/(b-a);
    /* Scale the first two HF reference knots, cap excursions. ISO is the
     * camera's actual video sensitivity, not a claim about sensor dB. */
    r.iso=iso;
    r.black=(unsigned)(black+.5f);
    r.base=x2v_nr_u(q[0]*3u,176u);
    r.limit=x2v_nr_u(q[1]+q[1]/8u,312u);
    return r;
}
static inline uint16x8_t x2v_nr_mix(uint16x8_t a,uint16x8_t c,uint16x8_t b,struct x2v_nr m) {
    uint16x8_t l=vextq_u16(a,c,6),r=vextq_u16(c,b,2);
    uint16x8_t lo=vqsubq_u16(c,vdupq_n_u16(m.black));
    uint16x8_t t=vminq_u16(vdupq_n_u16(m.limit),vsraq_n_u16(vdupq_n_u16(m.base),lo,4));
    uint16x8_t peak=vmaxq_u16(vabdq_u16(c,l),vabdq_u16(c,r));
    uint16x8_t use=vandq_u16(vcltq_u16(peak,t),vcltq_u16(lo,vdupq_n_u16(7328)));
    /* Exact round-to-nearest (L+6*C+R+4)/8, even for values at rails.
     * Signed diff below gate is bounded; outside the gate is never selected. */
    int16x8_t delta=vreinterpretq_s16_u16(vaddq_u16(vsubq_u16(l,c),vsubq_u16(r,c)));
    uint16x8_t v=vreinterpretq_u16_s16(vrsraq_n_s16(vreinterpretq_s16_u16(c),delta,3));
    return vbslq_u16(use,v,c);
}
#endif
