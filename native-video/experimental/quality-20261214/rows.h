#ifndef X2V_QUALITY_ROWS
#define X2V_QUALITY_ROWS
#include "noise.h"
static inline uint16x8_t x2v_nr_load(const uint16_t *s,int cls,int full) {
    if (!cls) return vld1q_u16(s);
    uint16x8_t v=vrhaddq_u16(vld1q_u16(s-7936),vld1q_u16(s+7936));
    if (full)return v;
    const uint16x8_t mask = {0,65535,0,65535,0,65535,0,65535};
    return vbslq_u16(mask,v,vld1q_u16(s));
}
static inline uint16x8_t x2v_nr_lin(uint16x8_t v,uint16x4_t g,uint32x4_t offset) {
    uint32x4_t a=vqsubq_u32(vmull_u16(vget_low_u16(v),g),offset);
    uint32x4_t b=vqsubq_u32(vmull_u16(vget_high_u16(v),g),offset);
    return vqrshrn_high_n_u32(vqrshrn_n_u32(a,15),b,15);
}
static inline __attribute__((always_inline)) void x2v_nr_line(const uint16_t *s,uint16_t *__restrict d,
        struct x2v_nr m, uint16x4_t g,uint32x4_t off,int cls,int full) {
    uint16x8_t a=x2v_nr_load(s,cls,full),c=x2v_nr_load(s+8,cls,full);
    vst1q_u16(d,x2v_nr_lin(a,g,off));
    for (int x=8;x<3880;x+=8) {
        uint16x8_t b=x2v_nr_load(s+x+8,cls,full);
        vst1q_u16(d+x,x2v_nr_lin(x2v_nr_mix(a,c,b,m),g,off));
        a=c;
        c=b;
    }
    vst1q_u16(d+3880,x2v_nr_lin(c,g,off));
}
static inline void x2v_nr_rows(const struct prr_pre *p,const uint16_t *src,uint16_t *dst,
      float black,int begin,int end,struct x2v_hist_packet *packet,struct x2v_nr m,int full) {
    double span=(double)p->white-black;
    if(span<1024.)span=1024.;
    double gain=floor(65279.*32768./span+0.5);
    if(gain>65535.)gain=65535.;
    double bias=floor(black*gain+.5)-(double)(256<<15);
    uint16x4_t g=vdup_n_u16((uint16_t)gain);
    uint32x4_t off=vdupq_n_u32(bias>0?(uint32_t)bias:0);
    for(int r=begin;r<end;r++){
        const uint16_t *s=src+(size_t)(32+r)*3968+16;
        uint16_t *d=dst+(size_t)r*3968;
        int cls=r%6==5;
        if(packet && x2v_hist_sample_row(packet,r)){
            for(int x=0;x<3888;x+=32){
                uint16x8_t v=x2v_nr_load(s+x,cls,full);
                x2v_hist_put2(packet,r,x,vgetq_lane_u16(v,0),vgetq_lane_u16(v,1));
            }
        }
        if(cls)x2v_nr_line(s,d,m,g,off,1,full);
        else x2v_nr_line(s,d,m,g,off,0,full);
        if(packet)x2v_hist_mark_row(packet,r);
    }
    (void)p;
}
#endif
