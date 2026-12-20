/* G50-only candidate. One increment per optical sample; the exact sum
 * and count share a 64-bit bin. The 33-bit sum has headroom for all
 * 69,600 samples even when every input is 65535. No quantization.
 * Called by the same serialized preprocessor as g50_black, never a worker. */
#ifndef X2V_OB_PACKED
#define X2V_OB_PACKED
#include <stdint.h>
#include <string.h>
#include <math.h>
#ifndef OB_BANKS
#define OB_BANKS 1
#endif
_Static_assert(OB_BANKS==1 || OB_BANKS==2, "bank count");
#define OB_STEP (UINT64_C(1)<<33)
_Static_assert(UINT64_C(69600)*65535 < OB_STEP,"bin carry");
static float ob_packed(struct prr_pre *p,const uint16_t *src,struct x2v_hist_packet *packet) {
    const struct prr_pre_geom *g=&p->g;
    if (g->src_rows!=2946 || g->src_stride_px!=3968 ||
        g->ob_x[0][0]!=2 || g->ob_x[0][1]!=14 || g->ob_x[1][0]!=3906 || g->ob_x[1][1]!=3918 ||
        g->ob_y0!=40 || g->ob_y1!=2940)
        return g50_black(p,src,packet);
    static uint64_t bin[OB_BANKS][4096];
    memset(bin,0,sizeof bin);
    for(int y=40;y<2940;y++) {
        const uint16_t *line=src+(size_t)y*3968;
        if(y+12<2940) {
            __builtin_prefetch(line+12*3968+2);
            __builtin_prefetch(line+12*3968+3906);
        }
        for(unsigned k=0;k<2;k++) {
            const uint16_t *v=line+(k?3906:2);
            for(int x=0;x<12;x+=2) {
                unsigned a=v[x],b=v[x+1];
                bin[0][a>>4]+=OB_STEP+a;
                bin[OB_BANKS-1][b>>4]+=OB_STEP+b;
            }
            if(packet && !((y-40)%9)){
                memcpy(packet->ob+packet->nob,v,12*sizeof(*v));
                packet->nob+=12;
            }
        }
    }
    unsigned median=0,acc=0;
    for(;median<4096;median++) {
        uint64_t v=bin[0][median];
        if(OB_BANKS==2)v+=bin[1][median];
        acc+=(unsigned)(v>>33);
        if(acc>=34800)break;
    }
    const unsigned start=median<32?0:median-32,end=median>4063?4095:median+32;
    uint64_t sum=0;
    for(unsigned k=start;k<=end;k++){
        sum+=bin[0][k];
        if(OB_BANKS==2)sum+=bin[1][k];
    }
    return (float)((double)(sum&(OB_STEP-1))/(double)(sum>>33))+p->ob_bias;
}
#undef OB_STEP
#endif
