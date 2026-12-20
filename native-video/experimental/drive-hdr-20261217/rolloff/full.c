/* Full-raster post path only. The demosaic is OpenCV RGGB EA uint16.
 * Evaluate the archived CFA gate with the four phase averages in the
 * 3x3 footprint around each output sample. Phase order does not matter
 * to dr_fade. Borders reflect the closest interior row/column as in EA.
 * No tone curve, clamp, recoding, or temporal smoothing is baked in. */
#include "check.c"
int repair_full(uint16_t *plane,const uint32_t *sites,int n) {
    struct x2v_dpc_patch plan[X2V_DPC_MAX_SITES];
    size_t changed;
    if(n<0 || n>X2V_DPC_MAX_SITES || x2v_dpc_repair(plane,X2V_DPC_W,
        X2V_DPC_W*X2V_DPC_H,sites,n,plan,&changed)) return -1;
    return (int)changed;
}
int linear_full(const uint16_t *plane,const uint16_t *ea,const float *meta,float *linear,int guarded) {
    const int W=X2V_DPC_W,H=X2V_DPC_H;
    const float p3[9]={2.493496912f,-.931383618f,-.402710784f,-.829488970f,
        1.762664060f,.023624686f,.035845830f,-.076172389f,.956884524f};
    const float rec709[9]={3.2404542f,-1.5371385f,-.4985314f,-.969266f,
        1.8760108f,.041556f,.0556434f,-.2040259f,1.0572252f};
    const float gain=meta[11]/65279.f;
    int faded=0;
    for(int y=0;y<H;y++) for(int x=0;x<W;x++,ea+=3,linear+=3) {
        float raw[3]={(ea[0]-256.f)*gain*meta[0],(ea[1]-256.f)*gain,(ea[2]-256.f)*gain*meta[1]};
        float xyz[3];
        for(int c=0;c<3;c++) xyz[c]=dot(meta+2+3*c,raw);
        for(int c=0;c<3;c++) linear[c]=dot(p3+3*c,xyz);
        if(!guarded)continue;
        int cy=y==0?1:y==H-1?H-2:y,cx=x==0?1:x==W-1?W-2:x;
        const uint16_t *a=plane+cy*W+cx;
        uint32_t q[4]={4u*a[0],2u*(a[-1]+a[1]),2u*(a[-W]+a[W]),
            a[-W-1]+a[-W+1]+a[W-1]+a[W+1]};
        if(guarded==2 || q[0]>258048 || q[1]>258048 || q[2]>258048 || q[3]>258048) {
            float rgb[3];
            for(int c=0;c<3;c++)rgb[c]=dot(rec709+3*c,xyz);
            float fade=dr_fade(rgb,peak3(rgb),q,.25f),peak=peak3(linear);
            if(guarded==2) {
                int onGreen=(cy^cx)&1;
                float greenMax=onGreen?fmaxf(a[0],fmaxf(fmaxf(a[-W-1],a[-W+1]),fmaxf(a[W-1],a[W+1]))):
                                         fmaxf(fmaxf(a[-W],a[W]),fmaxf(a[-1],a[1]));
                float rbPeak=.25f*(onGreen?fmaxf(q[1],q[2]):fmaxf(q[0],q[3]));
                float green=raw[1];
                fade*=x2v_green_adjust(raw,meta[11],greenMax,rbPeak);
                if(green!=raw[1]) {
                    if(fade<=0.f) ++faded;
                    for(int c=0;c<3;c++) xyz[c]=dot(meta+2+3*c,raw);
                    for(int c=0;c<3;c++) linear[c]=dot(p3+3*c,xyz);
                    peak=peak3(linear);
                }
            }
            if(fade>0.f) {
                for(int c=0;c<3;c++) linear[c]=linear[c]*(1.f-fade)+peak*fade;
                ++faded;
            }
        }
    }
    return faded;
}
