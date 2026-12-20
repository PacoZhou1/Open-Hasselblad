/* Experimental 50p: shift the output midpoint by 32768, in Q15.
   Only for a proven signed range. vmlal computes modulo 2^32. The signed
   difference itself fits int32, and SQRSHRN uses the same rounding and
   inclusive clamps as the unsigned reference after the offset is restored. */
#ifndef X2V_MIDPOINT_50
#define X2V_MIDPOINT_50
#include "nr_rows.h"
#include <stdint.h>
static inline int mid_safe(uint32_t gain,uint32_t bias){
    return bias<=1073741824u && (uint64_t)65535*gain<=3221225471ull+bias;
}
static inline uint16x8_t mid_lin(uint16x8_t a,uint16x4_t g,uint32x4_t seed){
    int32x4_t lo=vreinterpretq_s32_u32(vmlal_u16(seed,vget_low_u16(a),g));
    int32x4_t hi=vreinterpretq_s32_u32(vmlal_u16(seed,vget_high_u16(a),g));
    int16x8_t both=vqrshrn_high_n_s32(vqrshrn_n_s32(lo,15),hi,15);
    return veorq_u16(vreinterpretq_u16_s16(both),vdupq_n_u16(32768));
}
static inline int mid_compatible(const struct prr_pre *p) {
    return p->class_first==5 && p->g.x0==16 && p->g.y0==32 &&
      p->g.width==3888 && p->g.height==2912 && p->g.src_rows==2946 &&
      p->g.src_stride_px==3968 && p->g.dst_stride_px==3968 && p->white==64681.f;
}
static inline __attribute__((always_inline)) void mid_line(const uint16_t *s,
    uint16_t *d,int repair,uint16x4_t g,uint32x4_t seed){
    #pragma clang loop unroll_count(4)
    for(int x=0;x<3888;x+=8){
        if(repair && !(x&31) && x+256<3888){
            __builtin_prefetch(s+x-7936+256,0,2);
            __builtin_prefetch(s+x+7936+256,0,2);
        }
        uint16x8_t a=x2v_nr_load(s+x,repair,1);
        vst1q_u16(d+x,mid_lin(a,g,seed));
    }
}
static void mid_rows(const struct x2v_pre_ops *ops,const struct prr_pre *p,
    const uint16_t *src,uint16_t *dst,float black,int first,int last,struct x2v_hist_packet *packet){
    if(!ops->class_all || !mid_compatible(p) || !isfinite(black) || black<0 || black>8192 ||
       (packet&&!x2v_hist_validate_pre(packet,p))){
        x2v_fused_rows(ops,p,src,dst,black,first,last,packet);return;
    }
    double g=floor(65279.*32768./((double)p->white-black)+.5);
    double b=floor(black*g+.5)-(256<<15);
    uint32_t bias=b>0?(uint32_t)b:0;
    if(!mid_safe((uint32_t)g,bias)){
        x2v_fused_rows(ops,p,src,dst,black,first,last,packet);return;
    }
    uint16x4_t gain=vdup_n_u16((uint16_t)g);
    uint32x4_t seed=vdupq_n_u32(0u-(bias+1073741824u));
    for(int r=first;r<last;r++){
        const uint16_t *s=src+(32+r)*3968+16;
        uint16_t *d=dst+r*3968;
        if(r%6==5)mid_line(s,d,1,gain,seed);
        else mid_line(s,d,0,gain,seed);
        if(packet && x2v_hist_sample_row(packet,r)){
            for(int x=0;x<3888;x+=32){
                uint16x8_t v=x2v_nr_load(s+x,r%6==5,1);
                x2v_hist_put2(packet,r,x,vgetq_lane_u16(v,0),vgetq_lane_u16(v,1));
            }
            x2v_hist_mark_row(packet,r);
        }
    }
}
#endif
