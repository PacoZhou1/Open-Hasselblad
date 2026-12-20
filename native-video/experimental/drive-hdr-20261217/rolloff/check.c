/* Offline numeric harness. No display, no camera, no Resolve project. */
#include <stdint.h>
#include "x2v_rolloff.h"
#include "x2v_green.h"
#include "oem_spotmap.h"
#include "display_shoulder.h"

/* Compile the actual DCTL sources as host scalar functions. This checks
 * their math; it is not evidence of a Resolve or Metal render. */
#define __DEVICE__ static inline
#define DEFINE_UI_PARAMS(name,label,type,value,...) static float name = value;
#define _sqrtf sqrtf
#define _exp2f exp2f
#define _log2f log2f
#define _logf logf
#define _fminf fminf
#define _fmaxf fmaxf
typedef struct { float r,g,b; } float3;
static inline float3 make_float3(float r,float g,float b) {return (float3){r,g,b};}
#define transform roll_linear
#include "X2V_Linear_Rolloff.dctl"
#undef transform
#define transform roll_hlg
#include "X2V_P3D65_to_HLG.dctl"
#undef transform

static struct x2v_roll_lut table;
void init_test(void) {x2v_roll_init(&table);}
void dctls(int n,const float *in,float stops,int enabled,float3 *linear,float3 *hlg) {
    x2vOn=enabled; x2vStops=stops; x2vHlgStops=stops;
    for(int i=0;i<n;i++,in+=3) {
        linear[i]=roll_linear(n,1,i,0,in[0],in[1],in[2]);
        hlg[i]=roll_hlg(n,1,i,0,in[0],in[1],in[2]);
    }
}
void pairs(int n,const float *p,struct x2v_roll *a,struct x2v_roll *b) {
    for(int i=0;i<n;i++) {
        a[i]=x2v_roll_pair(p[i]); b[i]=x2v_roll_fast(&table,p[i]);
    }
}
static inline float peak3(const float *v) {return fmaxf(v[0],fmaxf(v[1],v[2]));}
void guards(int n,const float *rgb,const uint32_t *q,float *fade) {
    for(int i=0;i<n;i++,rgb+=3,q+=4) fade[i]=dr_fade(rgb,peak3(rgb),q,1.f);
}
static inline float dot(const float *m,const float *v) {
    return m[0]*v[0]+m[1]*v[1]+m[2]*v[2];
}
/* Copy handed in by Python. Matches player-detail/src and the 4x4 pause
 * reference with a separate optional 2x2 linear proxy. RGGB only. */
int scene(uint16_t *plane,const float *meta,const uint32_t *sites,int n,int step,
          float *linear,uint8_t *flags,int guarded) {
    struct x2v_dpc_patch plan[X2V_DPC_MAX_SITES];
    size_t repaired=0;
    const int W=X2V_DPC_W,H=X2V_DPC_H;
    if((step!=4 && step!=2) || n<0 || n>X2V_DPC_MAX_SITES ||
       x2v_dpc_repair(plane,W,W*H,sites,n,plan,&repaired)) return -1;
    const float p3[9]={2.493496912f,-.931383618f,-.402710784f,-.829488970f,
        1.762664060f,.023624686f,.035845830f,-.076172389f,.956884524f};
    const float rec709[9]={3.2404542f,-1.5371385f,-.4985314f,-.969266f,
        1.8760108f,.041556f,.0556434f,-.2040259f,1.0572252f};
    const float gain=meta[11]/65279.f, norm=4.f/(step*step);
    for(int y=0;y<H;y+=step) for(int x=0;x<W;x+=step,linear+=3,flags++) {
        uint32_t q[4]={0};
        unsigned hi=0,lo=65535,greenMax=0;
        for(int j=0;j<step;j++) for(int k=0;k<step;k++) {
            unsigned s=plane[(y+j)*W+x+k];
            q[2*(j&1)+(k&1)]+=s;
            if(((j^k)&1) && s>greenMax) greenMax=s;
            if(s>hi)hi=s;
            if(s<lo)lo=s;
        }
        float raw[3]={(q[0]*norm-256.f)*gain*meta[0],
            ((q[1]+q[2])*(norm*.5f)-256.f)*gain,(q[3]*norm-256.f)*gain*meta[1]};
        float xyz[3],rgb[3];
        for(int c=0;c<3;c++) xyz[c]=dot(meta+2+3*c,raw);
        for(int c=0;c<3;c++) linear[c]=dot(p3+3*c,xyz);
        float peak=peak3(linear),fade=0.f;
        int changedGreen=0;
        if(hi>64512) {
            for(int c=0;c<3;c++) rgb[c]=dot(rec709+3*c,xyz);
            fade=dr_fade(rgb,peak3(rgb),q,norm);
            if(guarded==2 && greenMax>64512) {
                float green=raw[1];
                fade*=x2v_green_adjust(raw,meta[11],greenMax,fmaxf(q[0],q[3])*norm);
                if(raw[1]!=green) {
                    changedGreen=1;
                    for(int c=0;c<3;c++) xyz[c]=dot(meta+2+3*c,raw);
                    for(int c=0;c<3;c++) linear[c]=dot(p3+3*c,xyz);
                    peak=peak3(linear);
                }
            }
            if(guarded && fade>0.f)
                for(int c=0;c<3;c++) linear[c]=linear[c]*(1.f-fade)+peak*fade;
        }
        *flags=(hi < 256.f+.98f*65279.f) | ((lo>=65408)<<1) |
               ((fade>0.f)<<2) | ((fade==1.f)<<3) | ((hi>=65408)<<4) | (changedGreen<<5);
    }
    return (int)repaired;
}
