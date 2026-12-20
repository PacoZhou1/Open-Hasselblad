/* Full-height G50 low-ISO path. Collapse rows [r,r+2,r+4] to two loads
 * within a single owner's tile. Never borrow output from another worker.
 * No changed arithmetic: the mean still precedes the Q15 conversion. */
#ifndef X2V_G50_TRIOS_H
#define X2V_G50_TRIOS_H
#include "nr_rows.h"
#include <stddef.h>
enum { GT_W=3888, GT_STRIDE=3968, GT_SKIP=2*3968 };
static inline void gt_one(const uint16_t *s,uint16_t *dst,int repaired,
                          uint16x4_t gain,uint32x4_t off) {
    for(int x=0;x<GT_W;x+=8) {
        uint16x8_t a=repaired ? vrhaddq_u16(vld1q_u16(s+x-GT_SKIP),vld1q_u16(s+x+GT_SKIP))
                             : vld1q_u16(s+x);
        vst1q_u16(dst+x,x2v_nr_lin(a,gain,off));
    }
}
static inline void gt_three(const uint16_t *s,uint16_t *dst,
                            uint16x4_t gain,uint32x4_t off) {
    #pragma clang loop unroll_count(4)
    for(int x=0;x<GT_W;x+=8) {
        uint16x8_t top=vld1q_u16(s+x);
        uint16x8_t bottom=vld1q_u16(s+x+2*GT_SKIP);
        uint16x8_t middle=vrhaddq_u16(top,bottom);
        vst1q_u16(dst+x,x2v_nr_lin(top,gain,off));
        vst1q_u16(dst+x+GT_SKIP,x2v_nr_lin(middle,gain,off));
        vst1q_u16(dst+x+2*GT_SKIP,x2v_nr_lin(bottom,gain,off));
    }
}
static inline int gt_compatible(const struct prr_pre *p) {
    return p->class_first==5 && p->g.x0==16 && p->g.y0==32 &&
        p->g.width==GT_W && p->g.height==2912 && p->g.src_rows==2946 &&
        p->g.src_stride_px==GT_STRIDE && p->g.dst_stride_px==GT_STRIDE &&
        p->white==64681.f;
}
static inline void gt_rows(const struct x2v_pre_ops *ops,const struct prr_pre *p,
        const uint16_t *src,uint16_t *dst,float black,int start,int end,
        struct x2v_hist_packet *packet) {
    if(!ops->class_all || !gt_compatible(p) || !isfinite(black) ||
       (packet && !x2v_hist_validate_pre(packet,p))) {
        x2v_fused_rows(ops,p,src,dst,black,start,end,packet);
        return;
    }
    double span=(double)p->white-black;
    if(span<1024.)span=1024.;
    double scale=floor(65279.*32768./span+.5);
    if(scale>65535.)scale=65535.;
    double bias=floor(black*scale+.5)-(double)(256<<15);
    uint16x4_t g=vdup_n_u16((uint16_t)scale);
    uint32x4_t off=vdupq_n_u32(bias>0?(uint32_t)bias:0);
    const uint16_t *base=src+32*GT_STRIDE+16;
    for(int r=start;r<end;r++){
        const uint16_t *s=base+r*GT_STRIDE;
        uint16_t *d=dst+r*GT_STRIDE;
        if(r%6==3 && r+4<end) {
            gt_three(s,d,g,off);
            gt_one(s+GT_STRIDE,d+GT_STRIDE,0,g,off);
            gt_one(s+3*GT_STRIDE,d+3*GT_STRIDE,0,g,off);
            r+=4;
        } else {
            gt_one(s,d,r%6==5,g,off);
        }
    }
    /* Sample original reconstructed values BEFORE normalization and DPC.
     * No write to a shared variable outside this worker's packet range. */
    if(packet) for(int r=start;r<end;r++) {
        if (!x2v_hist_sample_row(packet,r)) continue;
        const uint16_t *s=base+r*GT_STRIDE;
        for(int x=0;x<GT_W;x+=32) {
            unsigned a,b;
            if(r%6==5) {
                a=(s[x-GT_SKIP]+s[x+GT_SKIP]+1u)>>1;
                b=(s[x-GT_SKIP+1]+s[x+GT_SKIP+1]+1u)>>1;
            }else {a=s[x];b=s[x+1];}
            x2v_hist_put2(packet,r,x,(uint16_t)a,(uint16_t)b);
        }
        x2v_hist_mark_row(packet,r);
    }
}
#endif
