/* Only for the player's *linear*, post-WB, post-matrix RGB.
 * Never apply to Bayer samples, histograms, AF/AE, or the shared YUV callback.
 * T(x) = a + (x-a) s / (x-a+s), a = 5/8, s = 1-a above knee.
 * T(max)/max keeps chromaticity while sensor colour is reliable. When two
 * phases top out and the remaining phases & RGB are bright, ease false
 * chroma. Full neutralization needs all four phase means at the ceiling.
 * No history, adaptive gain or extra image pass. */
#ifndef X2V_DR_DISPLAY_SHOULDER_H
#define X2V_DR_DISPLAY_SHOULDER_H
#define X2V_DISPLAY_KNEE 0.625f
#define X2V_NEAR_LOW 64512.f
#define X2V_NEAR_TOP 65408.f
static inline float dr_smooth(float value,float low,float high)
{
    float t=(value-low)/(high-low);
    if (t<=0.f) return 0.f;
    if (t>=1.f) return 1.f;
    return t*t*(3.f-2.f*t);
}

/* Sort phase averages, keeping G1/G2 distinct and independent of Bayer order.
 * Low saturated-primary components must be left intact; do not use an average
 * or a single hot phase to whiten a coloured object. */
static inline float dr_fade(const float rgb[3],float peak,const uint32_t sums[4],float norm)
{
    float q[4];
    for (int i=0;i<4;++i) {
        float v=sums[i]*norm;
        int j=i;
        while (j && q[j-1]>v) {q[j]=q[j-1]; --j;}
        q[j]=v;
    }
    if (q[0]<=12288.f || q[2]<=55296.f) return 0.f;
    float minrgb=rgb[0]<rgb[1]?rgb[0]:rgb[1];
    if (rgb[2]<minrgb) minrgb=rgb[2];
    float partial=dr_smooth(q[0],12288.f,31744.f)*dr_smooth(q[1],29696.f,49152.f)
                 *dr_smooth(q[2],55296.f,64512.f)*dr_smooth(minrgb,.25f,.625f)*.96875f;
    float full=dr_smooth(q[0],X2V_NEAR_LOW,X2V_NEAR_TOP);
    return (partial+(1.f-partial)*full)*dr_smooth(peak,X2V_DISPLAY_KNEE,1.f);
}
static inline void dr_shoulder_scalar(float rgb[3], const uint32_t sums[4], float norm)
{
    const float k = X2V_DISPLAY_KNEE, s = 1.f-k;
    float x = rgb[0] > rgb[1] ? rgb[0] : rgb[1];
    if (rgb[2] > x) x = rgb[2];
    if (x > k) {
        float d = x-k;
        float f = (d + k*s)/(x*(d+s));
        float t=dr_fade(rgb,x,sums,norm);
        for (int i=0; i<3; ++i) rgb[i] *= f;
        if (t>0.f) {
            const float white=x>1.f ? 1.f : x;
            for (int i=0;i<3;++i) rgb[i]+=(white-rgb[i])*t;
        }
    }
}
#if defined(__aarch64__)
#include <arm_neon.h>
static inline float32x4_t dr_smooth4(float32x4_t v,float lo,float hi)
{
    float32x4_t t=vmulq_n_f32(vsubq_f32(v,vdupq_n_f32(lo)),1.f/(hi-lo));
    t=vminq_f32(vdupq_n_f32(1.f),vmaxq_f32(vdupq_n_f32(0.f),t));
    return vmulq_f32(vmulq_f32(t,t),vfmsq_n_f32(vdupq_n_f32(3.f),t,2.f));
}
/* The existing four-pixel vector path is in 4095*x + 0.5 LUT index space.
 * Preserve all sub-knee lanes verbatim, including rounding bias. */
static inline void dr_shoulder_neon(float32x4_t rgb[3], const float32x4_t sums[4])
{
    const float k = X2V_DISPLAY_KNEE, s = 1.f-k;
    const float32x4_t bias = vdupq_n_f32(0.5f);
    float32x4_t peak = vmaxq_f32(vmaxq_f32(rgb[0],rgb[1]),rgb[2]);
    if (vmaxvq_f32(peak) <= k*4095.f+0.5f) return;
    /* d = max(0, x-k)*4095.  Factor = N/(N+d^2), N=(d+k*s*4095)*4095.
     * d=0 gives the exact factor 1 even in a vector crossing the knee.
     * Keep numerator and denominator positive even in negative RGB lanes. */
    float32x4_t d = vmaxq_f32(vsubq_f32(peak,vdupq_n_f32(k*4095.f+.5f)),vdupq_n_f32(0.f));
    float32x4_t sq = vmulq_f32(d,d);
    float32x4_t num = vfmaq_n_f32(vdupq_n_f32(k*s*4095.f*4095.f), d, 4095.f);
    float32x4_t den = vaddq_f32(num, sq);
    float32x4_t f = vdivq_f32(num,den);
    const float32x4_t rgbmin=vminq_f32(vminq_f32(rgb[0],rgb[1]),rgb[2]);
    for (int i=0;i<3;++i)
        rgb[i]=vfmaq_f32(bias,vsubq_f32(rgb[i],bias),f);
    /* Four phases x four source samples. Compute the middle order statistics
     * only for vectors which can contain at least two almost-clipped phases. */
    const float32x4_t a=vminq_f32(sums[0],sums[1]), b=vminq_f32(sums[2],sums[3]);
    const float32x4_t mn=vminq_f32(a,b);
    if (vmaxvq_f32(mn)>4.f*12288.f) {
        const float32x4_t u=vmaxq_f32(a,b);
        const float32x4_t v=vminq_f32(vmaxq_f32(sums[0],sums[1]),vmaxq_f32(sums[2],sums[3]));
        const float32x4_t q2=vmaxq_f32(u,v), q1=vminq_f32(u,v);
        if (vmaxvq_f32(q2)<=4.f*55296.f) return;
        float32x4_t t=vmulq_f32(dr_smooth4(mn,4.f*12288.f,4.f*31744.f),
                                dr_smooth4(q1,4.f*29696.f,4.f*49152.f));
        t=vmulq_f32(t,dr_smooth4(q2,4.f*55296.f,4.f*64512.f));
        t=vmulq_f32(t,dr_smooth4(rgbmin,.25f*4095.f+.5f,.625f*4095.f+.5f));
        t=vmulq_n_f32(t,.96875f);
        const float32x4_t full=dr_smooth4(mn,4.f*X2V_NEAR_LOW,4.f*X2V_NEAR_TOP);
        t=vfmaq_f32(t,vsubq_f32(vdupq_n_f32(1.f),t),full);
        t=vmulq_f32(t,dr_smooth4(peak,k*4095.f+.5f,4095.5f));
        const float32x4_t white=vminq_f32(peak,vdupq_n_f32(4095.5f));
        for (int i=0;i<3;++i)
            rgb[i]=vfmaq_f32(rgb[i],vsubq_f32(white,rgb[i]),t);
    }
}
#endif
/* Playback repairs only the affected RGB cells after the main render.
 * Use the identical arithmetic on those cells to avoid rare bright speckles. */
static inline void dr_shoulder_cell(float codes[3],const uint32_t sums[4])
{
#if defined(__aarch64__)
    float32x4_t x[3] = { vdupq_n_f32(codes[0]),vdupq_n_f32(codes[1]),vdupq_n_f32(codes[2]) };
    float32x4_t q[4];
    for (int i=0;i<4;++i) q[i]=vdupq_n_f32((float)sums[i]);
    dr_shoulder_neon(x,q);
    for (int i=0;i<3;++i) codes[i]=vgetq_lane_f32(x[i],0);
#else
    if (codes[0] <= 4095.f*X2V_DISPLAY_KNEE+.5f &&
        codes[1] <= 4095.f*X2V_DISPLAY_KNEE+.5f &&
        codes[2] <= 4095.f*X2V_DISPLAY_KNEE+.5f) return;
    for (int i=0;i<3;++i) codes[i]=(codes[i]-.5f)/4095.f;
    dr_shoulder_scalar(codes,sums,.25f);
    for (int i=0;i<3;++i) codes[i]=codes[i]*4095.f+.5f;
#endif
}
#endif
