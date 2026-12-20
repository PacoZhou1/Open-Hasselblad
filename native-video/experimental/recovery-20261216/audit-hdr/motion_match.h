#ifndef X2V_MOTION_MATCH_H
#define X2V_MOTION_MATCH_H
/* Motion-only exception for the nonlinear highlight guard. The raw decoder
 * plane stays untouched. Reuse 4x coefficients and the very same shoulder
 * for the four children of one 8x cell. No full-size RGB intermediate. */
static inline void match_near_top8(const struct prr_view *v,const uint16_t *base,
                                    int sp,uint8_t *dst)
{
    uint32x4_t acc[4] = {0};
    for (int y=0;y<4;++y) {
        const uint16x4x2_t a = vld2_u16(base+(size_t)y*sp);
        const uint16x4x2_t b = vld2_u16(base+(size_t)(y+4)*sp);
        const int phase = (y&1)*2;
        acc[phase] = vpadalq_u16(acc[phase],vcombine_u16(a.val[0],b.val[0]));
        acc[phase+1] = vpadalq_u16(acc[phase+1],vcombine_u16(a.val[1],b.val[1]));
    }
    uint32x4_t mx = vmaxq_u32(vmaxq_u32(acc[0],acc[1]),vmaxq_u32(acc[2],acc[3]));
    if (vmaxvq_u32(mx)<=(uint32_t)(4.f*X2V_NEAR_LOW)) return;
    float32x4_t q[4],ch[3]={vdupq_n_f32(v->k0[0]),vdupq_n_f32(v->k0[1]),vdupq_n_f32(v->k0[2])};
    for(int j=0;j<4;++j) {
        q[j]=vcvtq_f32_u32(acc[j]);
        for(int c=0;c<3;++c)
            ch[c]=vfmaq_n_f32(ch[c],q[j],4.f*v->k[c][j]);
    }
    dr_shoulder_neon(ch,q);
    for(int c=0;c<3;++c) {
        int32_t idx[4];
        vst1q_s32(idx,vminq_s32(vmaxq_s32(vcvtq_s32_f32(ch[c]),vdupq_n_s32(0)),
                                vdupq_n_s32(4095)));
        dst[c]=(uint8_t)((v->lut[idx[0]]+v->lut[idx[1]]+v->lut[idx[2]]+v->lut[idx[3]]+2)>>2);
    }
}

static inline void match_near_top8_group(const struct prr_view *v,const uint16_t *base,
                                          int sp,uint8_t *dst,const float32x4_t q4[4]) {
    /* q4 is the sum of four non-negative child sums divided by 4.
     * If max(q4)<=64512 no child mean can pass the 64512 fade gate. */
    const float32x4_t peak=vmaxq_f32(vmaxq_f32(q4[0],q4[1]),vmaxq_f32(q4[2],q4[3]));
    if (vmaxvq_f32(peak)<=X2V_NEAR_LOW) return;
    float peaks[4];
    vst1q_f32(peaks,peak);
    for(int i=0;i<4;++i)
        if(peaks[i]>X2V_NEAR_LOW) match_near_top8(v,base+8*i,sp,dst+3*i);
}
#endif
