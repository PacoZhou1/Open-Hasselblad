/* Each worker owns just two corrected lines (15,552 bytes). Every slice
 * seeds both lines from RAW, so the schedule never determines the result.
 * Consume 'above' before reusing the same bytes for 'below'. No history. */
struct x2v_cache { _Alignas(64) uint16_t line[2][3888]; };
static inline void x2v_loadrow(uint16_t *target,const uint16_t *src,int r,int full) {
    const uint16_t *s=src+(size_t)(32+r)*3968+16;
    for(int x=0;x<3888;x+=8) vst1q_u16(target+x,x2v_nr_load(s+x,r%6==5,full));
}
static inline void x2v_unfiltered(uint16_t *dst,const uint16_t *src,int r,int full,
                                uint16x4_t g,uint32x4_t off) {
    const uint16_t *s=src+(size_t)(32+r)*3968+16;
    uint16_t *d=dst+(size_t)r*3968;
    for(int x=0;x<3888;x+=8) vst1q_u16(d+x,x2v_nr_lin(x2v_nr_load(s+x,r%6==5,full),g,off));
}
static inline __attribute__((always_inline)) void x2v_cacheline(
        const uint16_t *__restrict cbuf,uint16_t *__restrict swap,
        const uint16_t *__restrict below,uint16_t *__restrict out,struct x2v_nr m,
        uint16x4_t g,uint32x4_t off,int cls,int full) {
    uint16x8_t a=vld1q_u16(cbuf),c=vld1q_u16(cbuf+8);
    vst1q_u16(out,x2v_nr_lin(a,g,off));
    vst1q_u16(swap,x2v_nr_load(below,cls,full));
    #pragma clang loop unroll_count(4)
    for(int x=8;x<3880;x+=8) {
        if(!(x&31) && x<3888-320){
            if(cls){
                __builtin_prefetch(below+x-7936+320,0,2);
                __builtin_prefetch(below+x+7936+320,0,2);
            }
            if(!cls || !full)__builtin_prefetch(below+x+320,0,2);
            __builtin_prefetch(out+x+320,1,2);
        }
        uint16x8_t b=vld1q_u16(cbuf+x+8);
        uint16x8_t u=vld1q_u16(swap+x);
        uint16x8_t d=x2v_nr_load(below+x,cls,full);
        vst1q_u16(swap+x,d);
        vst1q_u16(out+x,x2v_nr_lin(x2v_cross(a,c,b,u,d,m),g,off));
        a=c;c=b;
    }
    vst1q_u16(out+3880,x2v_nr_lin(c,g,off));
    vst1q_u16(swap+3880,x2v_nr_load(below+3880,cls,full));
}
static inline void x2v_cached_rows(const struct prr_pre *p,const uint16_t *src,uint16_t *dst,
        float black,int begin,int end,struct x2v_hist_packet *packet,struct x2v_nr m,int full,
        struct x2v_cache *buf) {
    (void)p;
    double span=(double)p->white-black;
    if(span<1024.)span=1024.;
    double gain=floor(65279.*32768./span+0.5);
    if(gain>65535.)gain=65535.;
    double bias=floor(black*gain+.5)-(double)(256<<15);
    uint16x4_t g=vdup_n_u16((uint16_t)gain);
    uint32x4_t off=vdupq_n_u32(bias>0?(uint32_t)bias:0);
    if(packet)for(int r=begin;r<end;r++) {
        if(x2v_hist_sample_row(packet,r)) {
            const uint16_t *s=src+(size_t)(32+r)*3968+16;
            for(int x=0;x<3888;x+=32) {
                uint16x8_t v=x2v_nr_load(s+x,r%6==5,full);
                x2v_hist_put2(packet,r,x,vgetq_lane_u16(v,0),vgetq_lane_u16(v,1));
            }
        }
        x2v_hist_mark_row(packet,r);
    }
    for(int k=0;k<2;k++) {
        int r=begin+k;
        if(r<end && r<2){x2v_unfiltered(dst,src,r,full,g,off);r+=2;}
        if(r<end && r<2910){
            uint16_t *a=buf->line[0],*b=buf->line[1];
            x2v_loadrow(a,src,r-2,full);
            x2v_loadrow(b,src,r,full);
            for(;r<end && r<2910;r+=2) {
                const uint16_t *s=src+(size_t)(34+r)*3968+16;
                uint16_t *d=dst+(size_t)r*3968;
                if(r%6==3)x2v_cacheline(b,a,s,d,m,g,off,1,full);
                else x2v_cacheline(b,a,s,d,m,g,off,0,full);
                uint16_t *t=a;a=b;b=t;
            }
        }
        if(r<end)x2v_unfiltered(dst,src,r,full,g,off);
    }
}
