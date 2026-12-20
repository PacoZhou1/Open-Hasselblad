/* One corrected linear source -> two shoulders -> one SDR BT.709 output transform. */
#include <stdint.h>
#include <math.h>
#include <string.h>
#include "oem_spotmap.h"
#include "display_shoulder.h"
#include "x2v_rolloff.h"
enum {W=1944,H=1456,RW=3888,RH=2912,TW=W*2};
static float lut[65537];
void init709(void) {
    for(unsigned i=0;i<=65536;i++) {
        double a=i/65536.;
        lut[i]=a<.018 ? 4.5*a : 1.099*pow(a,.45)-.099;
    }
}
static inline float signal709(float x) {
    return lut[(int)lrintf(fmaxf(0,fminf(x,1))*65536.f)];
}
static inline float dot(const float *a,const float *x) {
    return a[0]*x[0]+a[1]*x[1]+a[2]*x[2];
}

/* M is the PRRF 12-float WB, XYZ and exposure record for this exact packet.
   A 2x2 Bayer cell contributes both green photosites, R and B; no extra crop. */
int pair709(uint16_t *raw,const float *m,const uint32_t *sites,int n,
            uint16_t *yplane,uint16_t *cb,uint16_t *cr,uint64_t *metrics) {
    struct x2v_dpc_patch plan[X2V_DPC_MAX_SITES];
    size_t fixed=0;
    if(n<0||n>X2V_DPC_MAX_SITES||x2v_dpc_repair(raw,RW,RW*RH,sites,n,plan,&fixed))return -1;
    const float xyz2rgb[9]={3.2404542f,-1.5371385f,-.4985314f,
       -.969266f,1.8760108f,.041556f,.0556434f,-.2040259f,1.0572252f};
    float mat[9];
    for(int i=0;i<3;i++) for(int j=0;j<3;j++){
       float t=0;
       for(int k=0;k<3;k++)t+=xyz2rgb[i*3+k]*m[2+k*3+j];
       mat[i*3+j]=t*(j==0?m[0]:j==2?m[1]:1.f)*m[11]/65279.f;
    }
    const uint32_t empty[4]={0};
    memset(metrics,0,sizeof(uint64_t)*3*2047);
    for(int y=0;y<H;y+=2) for(int x=0;x<W;x+=2){
        float u[2]={0},v[2]={0};
        for(int row=0;row<2;row++) for(int col=0;col<2;col++){
            const uint16_t *z=raw+(y+row)*2*RW+2*(x+col);
            const uint32_t sums[4]={z[0],z[1],z[RW],z[RW+1]};
            const float a[3]={z[0]-256.f,.5f*(z[1]+z[RW])-256.f,z[RW+1]-256.f};
            float rgb[3]={dot(mat,a),dot(mat+3,a),dot(mat+6,a)};
            const float top=fmaxf(rgb[0],fmaxf(rgb[1],rgb[2]));
            // Freeze the same near-white colour treatment before BOTH shoulders.
            if(top>.625f && (z[0]>64512||z[1]>64512||z[RW]>64512||z[RW+1]>64512)){
                const float mix=dr_fade(rgb,top,sums,1);
                for(int i=0;i<3;i++)rgb[i]+=(top-rgb[i])*mix;
            }
            float before[3]={rgb[0],rgb[1],rgb[2]};
            dr_shoulder_scalar(before,empty,1);
            const float f=x2v_roll_scale(top);
            int code[2];
            for(int j=0;j<2;j++){
                float r=signal709(j?rgb[0]*f:before[0]);
                float g=signal709(j?rgb[1]*f:before[1]);
                float b=signal709(j?rgb[2]*f:before[2]);
                float yy=.2126f*r+.7152f*g+.0722f*b;
                code[j]=(int)lrintf(64.f+876.f*yy);
                yplane[(y+row)*TW+x+col+j*W]=(uint16_t)code[j];
                u[j]+=b-yy;v[j]+=r-yy;
            }
            int delta=code[0]-code[1];
            if(delta < -876 || delta > 876)return -2;
            int bin=top<=.5f?0:top<1.f?1:2;
            ++metrics[bin*2047+1023+delta];
        }
        for(int j=0;j<2;j++){
            int pos=(y/2)*W+(x+j*W)/2;
            cb[pos]=(uint16_t)lrintf(512.f+u[j]*(112.f/.9278f));
            cr[pos]=(uint16_t)lrintf(512.f+v[j]*(112.f/.7874f));
        }
    }
    return (int)fixed;
}
