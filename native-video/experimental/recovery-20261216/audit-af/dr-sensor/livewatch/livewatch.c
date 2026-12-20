/* Host-only MODE21 monitor study. Input is the corrected linear encoder
 * plane. No sensor, native callback, file publishing or display ownership.
 * The worker consumes only its own compact sample. */
#include <stdint.h>
#include <stddef.h>
#include <math.h>
#include <string.h>
#include "display_shoulder.h"
#if defined(__aarch64__)
#include <arm_neon.h>
#endif

enum { W=486,H=364, N=W*H };
static const uint8_t row_index[3][8]={
    {4,3}, {2,1,6,5}, {0,1,2,3,4,5,6,7}
};

/* Use the live producer's fixed normalized 3888 x 2912 raster. A dense
 * 3888 stride is accepted for archived, decoded frames in the harness. */
int lw_sample(const uint16_t *in,int stride,size_t length,uint16_t *phase,
              size_t capacity,int rows) {
    if (!in || !phase || (stride!=3968 && stride!=3888) ||
        length<(size_t)stride*2912 || capacity<4*N ||
        (rows!=2 && rows!=4 && rows!=8)) return -1;
    const uint8_t *selector=row_index[rows==8?2:rows==4?1:0];
    for(int y=0;y<H;y++) {
        const uint16_t *base=in+(size_t)y*8*stride;
        uint16_t *dest=phase+y*W*4;
        int x=0;
#if defined(__aarch64__)
        for(;x+4<=W;x+=4) {
            uint32x4_t sum[4][2]={0};
            for(int r=0;r<rows;r++) {
                const int k=(r&1)*2;
                const uint16_t *a=base+selector[r]*stride+x*8;
                for(int half=0;half<2;half++) {
                    uint16x8x2_t p=vld2q_u16(a+half*16);
                    sum[k][half]=vpadalq_u16(sum[k][half],p.val[0]);
                    sum[k+1][half]=vpadalq_u16(sum[k+1][half],p.val[1]);
                }
            }
            uint16x4x4_t q;
            for(int c=0;c<4;c++) {
                uint32x4_t v=vpaddq_u32(sum[c][0],sum[c][1]);
                q.val[c]=rows==8 ? vrshrn_n_u32(v,4) :
                         rows==4 ? vrshrn_n_u32(v,3) : vrshrn_n_u32(v,2);
            }
            vst4_u16(dest+x*4,q);
        }
#endif
        for(;x<W;x++) {
            unsigned q[4]={0};
            for(int r=0;r<rows;r++) {
                const uint16_t *a=base+selector[r]*stride+x*8;
                for(int j=0;j<8;j++) q[2*(r&1)+(j&1)]+=a[j];
            }
            for(int c=0;c<4;c++)dest[4*x+c]=(uint16_t)((q[c]+rows)/(2*rows));
        }
    }
    return 0;
}

void lw_lut(uint8_t *lut) {
    for(int j=0;j<65536;j++)
        lut[j]=(uint8_t)lrintf(255.f*powf(j/65535.f,1.f/2.2f));
}
static inline float peak(const float *p) {return fmaxf(p[0],fmaxf(p[1],p[2]));}
static inline float clip(float v) {return fminf(1.f,fmaxf(0.f,v));}
static inline float dot(const float *p,const float *q) {
    return p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
}
static const float p3[9]={
     2.493496912f,-.931383618f,-.402710784f,
    -.829488970f,1.762664060f,.023624686f,
     .035845830f,-.076172389f,.956884524f};
static const float rgb709[9]={3.2404542f,-1.5371385f,-.4985314f,
    -.969266f,1.8760108f,.041556f,.0556434f,-.2040259f,1.0572252f};

/* meta: WB R/B, camera-to-XYZ 3x3, per-slot PRRF gain. Both output planes
 * are from this sample only. Gain is one channel; never treat it as opacity. */
int lw_render(const uint16_t *q,size_t count,const float meta[12],
              uint8_t *pair,size_t capacity,const uint8_t *lut) {
    if (!q || count<4*N || !meta || !pair || capacity<4*N || !lut) return -1;
    for(int j=0;j<12;j++)if(!isfinite(meta[j]))return -1;
    if(meta[0]<=0 || meta[1]<=0 || meta[11]<=0 || meta[11]>1024.f ||
       meta[0]>32.f || meta[1]>32.f)return -1;
    const float *m=meta+2;
    for(int j=0;j<9;j++)if(fabsf(m[j])>16.f)return -1;
    float det=m[0]*(m[4]*m[8]-m[5]*m[7])-m[1]*(m[3]*m[8]-m[5]*m[6])
            +m[2]*(m[3]*m[7]-m[4]*m[6]);
    if(fabsf(det)<1e-9f)return -1;
    const float s=meta[11]/65279.f;
    const float wb[3]={s*meta[0],s,s*meta[1]};
    float transform[9];
    for(int j=0;j<3;j++)for(int c=0;c<3;c++)
        transform[j*3+c]=p3[j*3]*m[c]+p3[j*3+1]*m[3+c]+p3[j*3+2]*m[6+c];
    for(int i=0;i<N;i++,q+=4) {
        float v[3]={(q[0]-256.f)*wb[0],((q[1]+q[2])*.5f-256.f)*wb[1],
                    (q[3]-256.f)*wb[2]};
        float x[3]={dot(transform,v),dot(transform+3,v),dot(transform+6,v)};
        float z=peak(x);
        float fraction=1.f,fade=0.f;
        uint8_t gain=0;
        if(z>.625f) {
            const float d=z-.625f;
            fraction=(.625f+d/(1.f+d/.375f))/z;
            gain=(uint8_t)lrintf(255.f*clip(-.25f*log2f(fraction)));
        }
        if(q[0]>64512 || q[1]>64512 || q[2]>64512 || q[3]>64512) {
            const float xyz[3]={dot(m,v),dot(m+3,v),dot(m+6,v)};
            const float g[3]={dot(rgb709,xyz),dot(rgb709+3,xyz),dot(rgb709+6,xyz)};
            const uint32_t phase[4]={q[0],q[1],q[2],q[3]};
            fade=dr_fade(g,peak(g),phase,1.f);
        }
        for(int j=0;j<3;j++) {
            float mix=(x[j]*(1.f-fade)+z*fade)*fraction;
            pair[i*3+j]=lut[(unsigned)(clip(mix)*65535.f+.5f)];
        }
        pair[N*3+i]=gain;
    }
    return 0;
}
