/* Only process the two non-green CFA positions; G1/G2 are left at the
 * exact value produced by baseline reconstruction and normalization.
 * Source x runs in 16-pixel groups. All reads remain in that row. */
static inline uint16x8x2_t rb_load(const uint16_t *s,int cls,int full) {
    uint16x8_t a=x2v_nr_load(s,cls,full),b=x2v_nr_load(s+8,cls,full);
    return vuzpq_u16(a,b);
}
static inline void rb_store(uint16_t *d,uint16x8x2_t lanes,uint16x4_t g,uint32x4_t off) {
    uint16x8x2_t pair=vzipq_u16(x2v_nr_lin(lanes.val[0],g,off),x2v_nr_lin(lanes.val[1],g,off));
    vst1q_u16(d,pair.val[0]);vst1q_u16(d+8,pair.val[1]);
}
static inline __attribute__((always_inline)) void rb_line(const uint16_t *s,uint16_t *d,
        int cls,int full,int plane,struct x2v_nr m,uint16x4_t g,uint32x4_t off) {
    uint16x8x2_t a=rb_load(s,cls,full),b=rb_load(s+16,cls,full);
    rb_store(d,a,g,off);
    #pragma clang loop unroll_count(2)
    for(int x=16;x<3872;x+=16) {
        if(!(x&31) && x<3888-320){
            if(cls){
                __builtin_prefetch(s+x-7936+320,0,2);
                __builtin_prefetch(s+x+7936+320,0,2);
            }
            if(!cls||!full)__builtin_prefetch(s+x+320,0,2);
            __builtin_prefetch(d+x+320,1,2);
        }
        uint16x8x2_t c=rb_load(s+x+16,cls,full),out=b;
        out.val[plane]=x2v_nr_mix(a.val[plane],b.val[plane],c.val[plane],m);
        rb_store(d+x,out,g,off);
        a=b;b=c;
    }
    rb_store(d+3872,b,g,off);
}
