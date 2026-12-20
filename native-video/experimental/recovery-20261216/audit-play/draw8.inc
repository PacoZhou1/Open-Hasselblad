/* One output group consumes 8 rows x 32 Bayer samples. Keep the four
 * planes independent until *after* the exact integer reduction. */
static inline float32x4x2_t rows8_phases(const uint16_t *p, size_t step)
{
    uint32x4_t e0=vdupq_n_u32(0), o0=e0, e1=e0, o1=e0;
    for (unsigned row=0; row<4; ++row) {
        const uint16_t *src=p+row*step;
        const uint16x8x2_t a=vld2q_u16(src), b=vld2q_u16(src+16);
        e0=vpadalq_u16(e0,a.val[0]); o0=vpadalq_u16(o0,a.val[1]);
        e1=vpadalq_u16(e1,b.val[0]); o1=vpadalq_u16(o1,b.val[1]);
    }
    float32x4x2_t pair;
    pair.val[0]=vcvtq_f32_u32(vpaddq_u32(e0,e1));
    pair.val[1]=vcvtq_f32_u32(vpaddq_u32(o0,o1));
    return pair;
}

static int rows8_neon(const struct prr_view *v,const uint16_t *base,int sp,uint8_t *o)
{
    /* Hoist immutable coefficients, leaving the exact A9 FMA order,
     * shoulder, LUT, scalar tail and sparse correction path intact. */
    const float32x4_t k0=vld1q_f32(v->k[0]),k1=vld1q_f32(v->k[1]),k2=vld1q_f32(v->k[2]);
    const float32x4_t b0=vdupq_n_f32(v->k0[0]),b1=vdupq_n_f32(v->k0[1]),b2=vdupq_n_f32(v->k0[2]);
    const int width=v->out_w;
    int x=0;
    for(;x+4<=width;x+=4,o+=12) {
        const uint16_t *p=base+8*x;
        if (x+24<=width)
            for (unsigned y=0;y<8;++y)
                __builtin_prefetch(p+(size_t)y*sp+144);
        const float32x4x2_t even=rows8_phases(p,2u*(size_t)sp);
        const float32x4x2_t odd=rows8_phases(p+sp,2u*(size_t)sp);
        float32x4_t ch[3]={b0,b1,b2}, q4[4];
#define X2V_DRAW8_PHASE(j,q) do { \
    ch[0]=vfmaq_laneq_f32(ch[0],q,k0,j); \
    ch[1]=vfmaq_laneq_f32(ch[1],q,k1,j); \
    ch[2]=vfmaq_laneq_f32(ch[2],q,k2,j); \
    q4[j]=vmulq_n_f32(q,0.25f); \
} while(0)
        X2V_DRAW8_PHASE(0,even.val[0]);
        X2V_DRAW8_PHASE(1,even.val[1]);
        X2V_DRAW8_PHASE(2,odd.val[0]);
        X2V_DRAW8_PHASE(3,odd.val[1]);
#undef X2V_DRAW8_PHASE
