/* MODE21 only. The ISP preview uses source y=18..2927 (2910 -> 970).
 * The encoded 3888 crop starts at (16,32). Project into the ISP lattice,
 * not by stretching 3888x2912 to 1300x970. The mapped sites are candidates,
 * never an unconditional interpolation mask. */
#ifndef X2V_PV_SPOTS_H
#define X2V_PV_SPOTS_H
#include "oem_spotmap.h"
#include <stdint.h>
#include <stddef.h>

enum { MAX_PEAKS=256, Y_STRIDE=1536, Y_W=1300, Y_H=970 };
struct peak { int x,y; uint8_t bg,u,v; };
static inline int peak_abs(int a) {return a<0?-a:a;}

static inline unsigned preview_spots(uint8_t *buf, size_t size, const uint32_t *sites, size_t count) {
    if (!buf || size < Y_STRIDE*Y_H*3/2 || !sites || count>X2V_DPC_MAX_SITES) return 0;
    struct peak list[MAX_PEAKS];
    unsigned n=0;
    uint8_t *uv=buf+Y_STRIDE*Y_H;
    for (size_t k=0;k<count;k++) {
        if (sites[k]>=X2V_DPC_W*X2V_DPC_H) return 0;
        int x=(sites[k]%X2V_DPC_W+16)/3, y=(sites[k]/X2V_DPC_W+14)/3;
        if (x<6 || x>=Y_W-7 || y<6 || y>=Y_H-6) continue;
        const uint8_t *p=buf+y*Y_STRIDE+x;
        if (p[1]>p[0]) {++p; ++x;}
        int c=*p;
        if (c<41 || c>200 || c<=p[-1] || c<=p[1] ||
            c<=p[-Y_STRIDE] || c<=p[Y_STRIDE]) continue;
        int min=255, max=0, sum=0;
        for (int dy=-2;dy<=2;dy++) for (int dx=-2;dx<=2;dx++) {
            if (peak_abs(dx)!=2 && peak_abs(dy)!=2) continue;
            int a=p[dy*Y_STRIDE+dx];
            sum+=a;
            if (a<min) min=a;
            if (a>max) max=a;
        }
        int bg=(sum+8)/16;
        if (bg>96 || max-min>32 || c-max<18 || c-bg<24) continue;
        int u=(x-1)/2, v=(y-1)/2;
        const uint8_t *q=uv+v*Y_STRIDE+u*2;
        int neutral[2]={0}, range=0, excess=0;
        for (int j=0;j<2;j++) {
            int low=255,high=0;
            for (int dy=-1;dy<=2;dy+=3) for (int dx=-1;dx<=2;dx+=3) {
                int a=q[dy*Y_STRIDE+dx*2+j];
                if (a<low) low=a;
                if (a>high) high=a;
                neutral[j]+=a;
            }
            neutral[j]=(neutral[j]+2)/4;
            if (high-low>range) range=high-low;
            for (int dy=0;dy<2;dy++) for (int dx=0;dx<2;dx++) {
                int delta=peak_abs(q[dy*Y_STRIDE+dx*2+j]-neutral[j]);
                if (delta>excess) excess=delta;
            }
        }
        /* Dark flat background and compact peak only. Reject edges, texture
         * and broad colour patches. No history, no allocation on callback. */
        if (range>22 || excess>65 || (excess<5 && c-bg<46)) continue;
        if (n==MAX_PEAKS) return 0;
        list[n++]=(struct peak){x,y,(uint8_t)bg,(uint8_t)neutral[0],(uint8_t)neutral[1]};
    }
    for (unsigned k=0;k<n;k++) {
        const struct peak a=list[k];
        uint8_t *p=buf+a.y*Y_STRIDE+a.x;
        for (int dy=-1;dy<=1;dy++) for (int dx=-1;dx<=1;dx++) {
            uint8_t *v=p+dy*Y_STRIDE+dx;
            if (*v>a.bg+8) *v=a.bg;
        }
        uint8_t *q=uv+((a.y-1)/2)*Y_STRIDE+((a.x-1)/2)*2;
        for (int dy=0;dy<2;dy++) for (int dx=0;dx<2;dx++) {
            uint8_t *t=q+dy*Y_STRIDE+dx*2;
            if (peak_abs(t[0]-a.u)>3) t[0]=a.u;
            if (peak_abs(t[1]-a.v)>3) t[1]=a.v;
        }
    }
    return n;
}
#endif
