/* The decoder owns its input; the gallery owns only the scaled RGB output.
 * Calculate exactly the same Bayer replacements as the encoder, then rerender
 * just the affected 4x4 cells. Two sites can map to one output pixel. */
#include "oem_spotmap.h"
#include "prr_view.h"
#include <string.h>

struct display_map {
    size_t count;
    uint32_t sites[X2V_DPC_MAX_SITES];
    struct x2v_dpc_patch plan[X2V_DPC_MAX_SITES];
};
static struct display_map display_map;

static inline void display_map_open(const char *name)
{
    FILE *f = fopen(name,"rb");
    display_map.count=0;
    if (!f) return;
    if (x2v_dpc_read_col(f,display_map.sites,X2V_DPC_MAX_SITES,&display_map.count))
        display_map.count=0;
    fclose(f);
}

static inline unsigned repair_display(const struct prr_view *v, const struct prr_dec *d,
                                      uint8_t *rgb, struct display_map *m)
{
    if (!m->count || v->scale!=4 || d->width!=X2V_DPC_W || d->height!=X2V_DPC_H ||
        v->out_w!=X2V_DPC_W/4 || v->out_h!=X2V_DPC_H/4 || d->stride%2 ||
        d->stride<X2V_DPC_W*2 || d->sync_rc) return 0;
    size_t sp=(size_t)d->stride/2;
    if (x2v_dpc_plan(d->fva,sp,d->frame_bytes/2,m->sites,m->count,m->plan)) return 0;
    unsigned n=0;
    for (size_t i=0;i<m->count;) {
        if (!m->plan[i].armed) { ++i; continue; }
        unsigned y=m->sites[i]/X2V_DPC_W & ~3u;
        unsigned x=m->sites[i]%X2V_DPC_W & ~3u;
        uint16_t cell[16];
        for (unsigned a=0;a<4;a++) memcpy(cell+a*4,d->fva+sp*(y+a)+x,8);
        for (size_t k=i;k<m->count && m->sites[k]<(y+4)*X2V_DPC_W;k++) {
            unsigned px=m->sites[k]%X2V_DPC_W;
            if (!m->plan[k].armed || (px&~3u)!=x) continue;
            cell[4*(m->sites[k]/X2V_DPC_W-y)+px-x]=m->plan[k].value;
            m->plan[k].armed=0;
            n++;
        }
        uint32_t sum[4]={0};
        for (unsigned a=0;a<16;a++) sum[((a>>1)&2)|(a&1)]+=cell[a];
        uint8_t *dst=rgb+3*((y/4)*v->out_w+x/4);
        for (int c=0;c<3;c++) {
            float u=v->k0[c];
            for (int a=0;a<4;a++) u+=v->k[c][a]*sum[a];
            dst[c]=v->lut[u>=4095?4095:u>0?(int)u:0];
        }
        ++i;
    }
    return n;
}
