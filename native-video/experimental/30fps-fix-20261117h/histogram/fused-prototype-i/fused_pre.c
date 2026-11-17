#include "fused_hist.h"
#include <math.h>
#include <string.h>
#define PRR_HIST_BINS 4096
#define PRR_BLACK_WINDOW 32
static float observed_black(struct prr_pre *p, const uint16_t *src, struct x2v_hist_packet *packet)
{
    uint32_t *h = p->hist;
    memset(h, 0, PRR_HIST_BINS * sizeof *h);
    uint32_t n = 0;
    for (int y = p->g.ob_y0; y < p->g.ob_y1; y++) {
        const uint16_t *s = src + (size_t)y * p->g.src_stride_px;
        for (int r = 0; r < 2; r++)
            for (int x = p->g.ob_x[r][0]; x < p->g.ob_x[r][1]; x++) {
                uint16_t observed=s[x];
                h[observed >> 4]++;
                if ((y-p->g.ob_y0)%9==0) packet->ob[packet->nob++]=observed;
                n++;
            }
    }
    if (!n)
        return NAN;
    uint32_t acc = 0;
    int m = 0;
    while (m < PRR_HIST_BINS - 1 && (acc += h[m]) < (n + 1) / 2)
        m++;
    uint32_t lo = (uint32_t)(m > PRR_BLACK_WINDOW ? m - PRR_BLACK_WINDOW : 0) << 4;
    uint32_t hi = (uint32_t)(m + PRR_BLACK_WINDOW + 1) << 4;
    uint64_t sum = 0, cnt = 0;
    for (int y = p->g.ob_y0; y < p->g.ob_y1; y++) {
        const uint16_t *s = src + (size_t)y * p->g.src_stride_px;
        for (int r = 0; r < 2; r++)
            for (int x = p->g.ob_x[r][0]; x < p->g.ob_x[r][1]; x++)
                if (s[x] >= lo && s[x] < hi) {
                    sum += s[x];
                    cnt++;
                }
    }
    return (float)((double)sum / (double)cnt) + p->ob_bias;
}

float x2v_fused_black(const struct x2v_pre_ops*ops,struct prr_pre*p,const uint16_t*src,struct x2v_hist_packet*packet){
 if(packet && (!x2v_hist_validate_pre(packet,p)||packet->nob)){packet->invalid=1;return ops->black(p,src);}
 return packet?observed_black(p,src,packet):ops->black(p,src);
}
void x2v_fused_rows(const struct x2v_pre_ops*ops,const struct prr_pre*p,const uint16_t*src,uint16_t*dst,float black,int first,int last,struct x2v_hist_packet*packet){
 if(packet && !x2v_hist_validate_pre(packet,p)){packet->invalid=1;packet=NULL;}
 if(!packet){ops->rows(p,src,dst,black,first,last);return;}
 if(ops->class_all)x2v_observed_all_rows(p,src,dst,black,first,last,packet);
 else x2v_observed_class_rows(p,src,dst,black,first,last,packet);
}
