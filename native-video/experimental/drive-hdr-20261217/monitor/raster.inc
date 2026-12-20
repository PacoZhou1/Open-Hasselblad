/* Private monitor pixels. No state or destination shared with prepare_native.
 * prr_pre_rows is the actual linked rate-specific class correction. The
 * monitor skips spatial NR; the recording path and its DPC are untouched. */
#include "patches.inc"
enum { MON_TILE=64, MON_GUARD=4, MON_PITCH=3968 };
struct mon_scratch {
    struct x2v_dpc_patch plan[X2V_DPC_MAX_SITES];
    uint32_t hist[4096];
    uint16_t rows[MON_PITCH*(MON_TILE+2*MON_GUARD)];
};
static int mon_raster(struct mon_scratch *tmp,const uint16_t *src,size_t bytes,
        const uint32_t *sites,size_t count,unsigned iso,uint16_t *out,float *out_black,
        uint64_t ticket,uint64_t until) {
    if (!tmp || !src || bytes!=3968u*2946u*2u || !out || !out_black ||
        count>X2V_DPC_MAX_SITES || (count&&!sites)) return 0;
    struct prr_pre p={.g=PRR_PRE_GEOM_MODE21,.white=64681.f,.class_first=5,.hist=tmp->hist};
    const float black=prr_pre_black(&p,src);
    if(!isfinite(black) || black<512.f || black>16384.f) return 0;
    size_t pos=0;
    for(unsigned y=0;y<2912;y+=MON_TILE) {
        if (!mon_budget(ticket,until)) return 0;
        unsigned bottom=y+MON_TILE>2912 ? 2912 : y+MON_TILE;
        unsigned origin=y>MON_GUARD ? y-MON_GUARD : 0;
        unsigned end=bottom+MON_GUARD>2912 ? 2912 : bottom+MON_GUARD;
        p.g.y0=32+(int)origin;
        p.class_first=(int)((5+6-origin%6)%6);
        prr_pre_rows(&p,src,tmp->rows,black,0,(int)(end-origin));
        size_t lo=pos;
        while(pos<count && sites[pos]/3888<bottom)pos++;
        if (pos>lo) {
            if (mon_plan(tmp->rows,MON_PITCH,origin,end-origin,iso,sites+lo,pos-lo,tmp->plan))return 0;
            for(size_t i=lo;i<pos;i++) if(tmp->plan[i-lo].armed) {
                unsigned n=sites[i];
                tmp->rows[(n/3888-origin)*MON_PITCH+n%3888]=tmp->plan[i-lo].value;
            }
        }
        for(unsigned r=y;r<bottom;r+=8) {
            if(lw_sample(tmp->rows+(r-origin)*MON_PITCH,MON_PITCH,MON_PITCH*8,
                out+(r/8)*mon_W*4,mon_W*4,8))return 0;
        }
    }
    *out_black=black;
    return pos==count && mon_budget(ticket,until);
}
