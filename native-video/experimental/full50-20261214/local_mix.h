/* Selective re-evaluation on the *source* before the DMA lease is returned.
 * Only provably possible DPC hits reach here. No read from the uncached
 * encoder surface. Must match the pixel operator in quality/rows.h. */
#ifndef X2V_LOCAL_MIX
#define X2V_LOCAL_MIX
static inline unsigned g50_filtered(const uint16_t *p,int cls,int x,unsigned v) {
    const struct x2v_nr n=x2v_frame_nr;
    if(!n.iso || x<8 || x>=3880)return v;
    unsigned s=v>n.black?v-n.black:0;
    if(s>=7328)return v;
    unsigned gate=x2v_nr_u(n.base+(s>>4),n.limit);
    unsigned a=g50_sample(p-2,cls),b=g50_sample(p+2,cls);
    return ((a>v?a-v:v-a)<gate && (b>v?b-v:v-b)<gate)?(a+6*v+b+4)/8:v;
}
#endif
