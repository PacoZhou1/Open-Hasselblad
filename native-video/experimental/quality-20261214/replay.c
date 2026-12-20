/* Exercise the actual ARM filter over archived 128px tiles. Cache contains
 * already decoded U16 values, not uncompanded sensor samples. Estimate only
 * the change to each value (never apply another transfer curve). */
#include "noise.h"
void replay(unsigned iso, const uint16_t *src,uint16_t *out,size_t n) {
    struct x2v_nr m=x2v_nr_curve(iso,4056);
    for(size_t i=0;i<n;i+=128) {
        uint16_t x[128],v[128];
        for(int k=0;k<128;k++) {
            int signal=(int)src[i+k]-256;
            x[k]=4056+(int)round(signal*(64681-4056)/65279.);
            v[k]=x[k];
        }
        if(m.iso)for(int k=8;k<120;k+=8)
            vst1q_u16(v+k,x2v_nr_mix(vld1q_u16(x+k-8),vld1q_u16(x+k),vld1q_u16(x+k+8),m));
        for(int k=0;k<128;k++) {
            int q=(int)src[i+k]+(int)round(((int)v[k]-x[k])*65279./(64681-4056));
            out[i+k]=q<0?0:q>65535?65535:q;
        }
    }
}
