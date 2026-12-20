/* Same native linear 709 as B5, before its display shoulder. The matrix is
 * XYZ-to-P3 D65 times the inverse of B5's XYZ-to-sRGB. Compute constant
 * transfer tables once per opt-in process. No statistics or exposure loops. */
static uint8_t m_gamma[20*512+1],m_gain[5*512+1];
static float m_inv[5*512+1];
static float m_value(uint32_t n) {
    float x;memcpy(&x,&n,sizeof x);return x;
}
static uint32_t m_key(float x) {
    uint32_t n;memcpy(&n,&x,sizeof n);return n;
}
static float m_shoulder(float x) {
    float d=x-.625f;
    return x<=.625f ? 1.f : (.625f+d/(1.f+d/.375f))/x;
}
void x2v_motion_tables(void) {
    for(unsigned i=0;i<=20u*512;i++) {
        float x=m_value(0x35800000u+(i<<14));
        m_gamma[i]=(uint8_t)lrintf(255.f*powf(x,1.f/2.2f));
    }
    for(unsigned i=0;i<=5u*512;i++) {
        float x=m_value(0x3f000000u+(i<<14));
        m_inv[i]=m_shoulder(x);
        m_gain[i]=(uint8_t)lrintf(255.f*fminf(1.f,-log2f(m_inv[i])*.25f));
    }
}
static inline uint8_t m_encode(float x) {
    if(x<=0x1p-20f)return 0;
    if(x>=1.f)return 255;
    return m_gamma[(m_key(x)-0x35800000u+8192u)>>14];
}
static inline void m_store(const struct prr_view *v,uint8_t *dst,float r,float g,float b) {
    size_t off=(size_t)(dst-v->motion_rgb);
    const float x=fmaxf(r,fmaxf(g,b));
    float inv=1.f;uint8_t gain=0;
    if(x>.625f) {
        if(x>=16.f){inv=m_shoulder(x);gain=255;}
        else {
            const unsigned key=(m_key(x)-0x3f000000u+8192u)>>14;
            inv=m_inv[key];gain=m_gain[key];
        }
    }
    uint8_t *base=v->motion_base+off,*map=v->motion_gain+off;
    base[0]=m_encode(r*inv);base[1]=m_encode(g*inv);base[2]=m_encode(b*inv);
    map[0]=map[1]=map[2]=gain;
}
static inline void m_p3(const float *rgb,float p3[3]) {
    p3[0]=.822592863f*rgb[0]+.177533914f*rgb[1];
    p3[1]=.033199479f*rgb[0]+.966783486f*rgb[1];
    p3[2]=.017085358f*rgb[0]+.072395769f*rgb[1]+.910301450f*rgb[2];
}
static inline void m_linear(const float32x4_t ch[3],float32x4_t p[3]) {
    float32x4_t rgb[3];
    for(int i=0;i<3;i++)rgb[i]=vmulq_n_f32(vsubq_f32(ch[i],vdupq_n_f32(.5f)),1.f/4095.f);
    p[0]=vfmaq_n_f32(vmulq_n_f32(rgb[0],.822592863f),rgb[1],.177533914f);
    p[1]=vfmaq_n_f32(vmulq_n_f32(rgb[0],.033199479f),rgb[1],.966783486f);
    p[2]=vfmaq_n_f32(vfmaq_n_f32(vmulq_n_f32(rgb[0],.017085358f),
                                        rgb[1],.072395769f),rgb[2],.910301450f);
}
static inline void m_group(const struct prr_view *v,uint8_t *dst,const float32x4_t ch[3]) {
    float32x4_t x[3];m_linear(ch,x);
    size_t off=(size_t)(dst-v->motion_rgb);
    uint8_t *base=v->motion_base+off,*gain=v->motion_gain+off;
    float32x4_t peak=vmaxq_f32(vmaxq_f32(x[0],x[1]),x[2]);
    if(vmaxvq_f32(peak)>.625f) {
        float32x4_t d=vmaxq_f32(vsubq_f32(peak,vdupq_n_f32(.625f)),vdupq_n_f32(0));
        float32x4_t num=vaddq_f32(d,vdupq_n_f32(.234375f));
        float32x4_t inv=vdivq_f32(num,vfmaq_f32(num,d,d));
        for(int k=0;k<3;k++)x[k]=vmulq_f32(x[k],inv);
        peak=vminq_f32(vdupq_n_f32(16),vmaxq_f32(vdupq_n_f32(.5f),peak));
        uint32x4_t key=vrshrq_n_u32(vsubq_u32(vreinterpretq_u32_f32(peak),vdupq_n_u32(0x3f000000u)),14);
        for(int i=0;i<4;i++)gain[3*i]=gain[3*i+1]=gain[3*i+2]=m_gain[key[i]];
    } else memset(gain,0,12);
    uint32x4_t key[3];
    for(int k=0;k<3;k++) {
        float32x4_t clipped=vminq_f32(vdupq_n_f32(1),vmaxq_f32(vdupq_n_f32(0x1p-20f),x[k]));
        key[k]=vrshrq_n_u32(vsubq_u32(vreinterpretq_u32_f32(clipped),vdupq_n_u32(0x35800000u)),14);
    }
    for(int i=0;i<4;i++)for(int k=0;k<3;k++)base[3*i+k]=m_gamma[key[k][i]];
}
/* Only the same exceptional group already rerendered by B5 is handled here.
 * Fade each corrected 4x child before averaging in *linear* P3. */
static inline void m_highlight(const struct prr_view *v,uint8_t *dst,const float32x4_t ch[3],
                               float32x4_t fade) {
    float total[3];
    float32x4_t p[3];m_linear(ch,p);
    float32x4_t white=vmaxq_f32(vmaxq_f32(p[0],p[1]),p[2]);
    for(int k=0;k<3;k++)total[k]=vaddvq_f32(vfmaq_f32(p[k],vsubq_f32(white,p[k]),fade));
    m_store(v,dst,total[0]*.25f,total[1]*.25f,total[2]*.25f);
}
