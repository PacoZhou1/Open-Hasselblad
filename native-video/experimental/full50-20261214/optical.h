/* Exact single-pass optical black: the 32-bin trim includes complete bins.
 * Store full sums, including low bits, not bin centers. One callback owner.
 * At most 69,600 observations, so the per-bin sum must be wider than u32. */
#include <stdint.h>
#include <string.h>
#include <math.h>
static float g50_black(struct prr_pre *p, const uint16_t *src, struct x2v_hist_packet *packet)
{
    static uint64_t totals[4096];
    memset(totals,0,sizeof totals);
    uint32_t *h=p->hist;
    memset(h,0,4096*sizeof(*h));
    uint32_t n=0;
    for (int y=p->g.ob_y0;y<p->g.ob_y1;y++){
        int prefetch=y+12;
        if(prefetch<p->g.ob_y1) {
            const uint16_t *q=src+(size_t)prefetch*p->g.src_stride_px;
            __builtin_prefetch(q+p->g.ob_x[0][0]);
            __builtin_prefetch(q+p->g.ob_x[1][0]);
        }
        const uint16_t *s=src+(size_t)y*p->g.src_stride_px;
        int sample=packet&&(y-p->g.ob_y0)%9==0;
        for(int r=0;r<2;r++){
            for(int x=p->g.ob_x[r][0];x<p->g.ob_x[r][1];x++){
                unsigned a=s[x],b=a>>4;
                ++h[b]; totals[b]+=a; n++;
                if(sample)packet->ob[packet->nob++]=(uint16_t)a;
            }
        }
    }
    if(!n)return NAN;
    unsigned m=0,u=0;
    while(m<4095&&(u+=h[m])<(n+1)/2)m++;
    uint64_t total=0;
    unsigned count=0;
    for(unsigned i=m>32?m-32:0;i<=m+32 && i<4096;i++){
        total+=totals[i];count+=h[i];
    }
    return (float)((double)total/count)+p->ob_bias;
}
