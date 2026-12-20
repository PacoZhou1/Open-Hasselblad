/* Additional offline measurement harness, linked into check.c for film runs.
 * P3 base, scalar gain, BT.2020 HLG, same nominal H=2 for both versions.
 * Temporal measurements precede the optional 4:2:0 HEVC encoder. */
#include "check.c"
static float gamma_lut[256];
static inline float code8(float x) {
    return nearbyintf(255.f*powf(fminf(1.f,fmaxf(x,0.f)),1.f/2.2f));
}
static inline float3 hlg_at(const float *x) {
    return make_float3(x2v_hlg_code( .753833034f*x[0]+.198597369f*x[1]+.047569597f*x[2]),
                       x2v_hlg_code( .045743849f*x[0]+.941777220f*x[1]+.012478931f*x[2]),
                       x2v_hlg_code(-.001210340f*x[0]+.017601717f*x[1]+.983608623f*x[2]));
}
static inline float luma(float3 v) {return .2627f*v.r+.678f*v.g+.0593f*v.b;}
static inline int narrow(float3 v) {return (int)lrintf(876.f*luma(v))+64;}
static inline struct x2v_roll previous(float x) {
    struct x2v_roll p={1.f,0.f};
    if(x>.625f) {
        float d=x-.625f;
        p.scale=(.625f+d/(1.f+d/.375f))/x;
        p.gain=fminf(1.f,-.25f*log2f(p.scale));
    }
    return p;
}
static inline float3 transport(const float *rgb,struct x2v_roll p) {
    float b[3];
    float scale=exp2f(2.f*(nearbyintf(255.f*p.gain)/255.f-1.f));
    for(int i=0;i<3;i++) b[i]=gamma_lut[(int)code8(rgb[i]*p.scale)]*scale;
    return hlg_at(b);
}
void screen(int n,const float *x,float3 *out,int16_t *metrics) {
    x2vHlgStops=2.f;
    for(int i=0;i<256;i++)gamma_lut[i]=powf(i/255.f,2.2f);
    for(int i=0;i<n;i++,x+=3,metrics+=4) {
        float z=peak3(x);
        out[i]=roll_hlg(n,1,i,0,x[0],x[1],x[2]);
        metrics[0]=(int16_t)narrow(out[i]);
        if(z<=.5f) {
            metrics[1]=metrics[2]=metrics[3]=0;
            continue;
        }
        struct x2v_roll p=previous(z);
        float scale=p.scale*exp2f(2.f*(p.gain-1.f));
        float rgb[3];
        for(int j=0;j<3;j++)rgb[j]=fmaxf(0.f,x[j])*scale;
        metrics[1]=(int16_t)(metrics[0]-narrow(hlg_at(rgb)));
        float3 old=transport(x,p),cur=transport(x,x2v_roll_fast(&table,z));
        metrics[2]=(int16_t)(narrow(cur)-narrow(old));
        metrics[3]=(int16_t)(narrow(cur)-metrics[0]);
    }
}
