/* Pair same-colour rows r and r^2, never neighbouring CFA channels.
 * Six samples share a common prediction. The residual term preserves a
 * difference between the two outputs. There is no temporal state.
 * Every output is written by exactly one worker. */
static inline __attribute__((always_inline)) void pair_line(
        const uint16_t *s,uint16_t *out,struct x2v_nr m,
        uint16x4_t g,uint32x4_t off,int cls0,int cls1,int full,int w0,int w1) {
    uint16x8_t a=x2v_nr_load(s,cls0,full),b=x2v_nr_load(s+7936,cls1,full);
    uint16x8_t c=x2v_nr_load(s+8,cls0,full),d=x2v_nr_load(s+7944,cls1,full);
    if(w0)vst1q_u16(out,x2v_nr_lin(a,g,off));
    if(w1)vst1q_u16(out+7936,x2v_nr_lin(b,g,off));
    #pragma clang loop unroll_count(2)
    for(int x=8;x<3880;x+=8) {
        if(!(x&31) && x<3888-320){
            if(cls0)__builtin_prefetch(s+x-7936+320,0,2);
            if(cls1)__builtin_prefetch(s+x+15872+320,0,2);
            __builtin_prefetch(s+x+320,0,2);
            __builtin_prefetch(s+x+7936+320,0,2);
            __builtin_prefetch(out+x+320,1,2);
            __builtin_prefetch(out+x+7936+320,1,2);
        }
        uint16x8_t e=x2v_nr_load(s+x+8,cls0,full);
        uint16x8_t f=x2v_nr_load(s+x+7944,cls1,full);
        uint16x8_t l=vextq_u16(a,c,6),r=vextq_u16(c,e,2);
        uint16x8_t t=vextq_u16(b,d,6),v=vextq_u16(d,f,2);
        uint16x8_t near0=vmaxq_u16(vabdq_u16(c,l),vabdq_u16(c,r));
        uint16x8_t near1=vmaxq_u16(vabdq_u16(d,t),vabdq_u16(d,v));
        uint16x8_t peak=vmaxq_u16(vmaxq_u16(near0,near1),vabdq_u16(c,d));
        uint16x8_t signal=vqsubq_u16(vmaxq_u16(c,d),vdupq_n_u16(m.black));
        uint16x8_t gate=vminq_u16(vdupq_n_u16(m.limit),vsraq_n_u16(vdupq_n_u16(m.base),signal,3));
        uint16x8_t use=vandq_u16(vcltq_u16(peak,gate),vcltq_u16(signal,vdupq_n_u16(7328)));
        uint16x8_t edges=vrhaddq_u16(vhaddq_u16(l,r),vhaddq_u16(t,v));
        uint16x8_t mid=vrhaddq_u16(vhaddq_u16(c,d),edges);
        uint16x8_t top=vrhaddq_u16(mid,vhaddq_u16(c,mid));
        uint16x8_t bot=vrhaddq_u16(mid,vhaddq_u16(d,mid));
        if(w0)vst1q_u16(out+x,x2v_nr_lin(vbslq_u16(use,top,c),g,off));
        if(w1)vst1q_u16(out+x+7936,x2v_nr_lin(vbslq_u16(use,bot,d),g,off));
        a=c;b=d;c=e;d=f;
    }
    if(w0)vst1q_u16(out+3880,x2v_nr_lin(c,g,off));
    if(w1)vst1q_u16(out+3880+7936,x2v_nr_lin(d,g,off));
}
static inline void x2v_nr_rows(const struct prr_pre *p,const uint16_t *src,uint16_t *dst,
      float black,int begin,int end,struct x2v_hist_packet *packet,struct x2v_nr m,int full) {
    double span=(double)p->white-black;
    if(span<1024.)span=1024.;
    double gain=floor(65279.*32768./span+0.5);
    if(gain>65535.)gain=65535.;
    double bias=floor(black*gain+.5)-(double)(256<<15);
    uint16x4_t g=vdup_n_u16((uint16_t)gain);
    uint32x4_t off=vdupq_n_u32(bias>0?(uint32_t)bias:0);
    if(packet) for(int r=begin;r<end;r++) {
        if(x2v_hist_sample_row(packet,r)) {
            const uint16_t *s=src+(size_t)(32+r)*3968+16;
            for(int x=0;x<3888;x+=32){
                uint16x8_t v=x2v_nr_load(s+x,r%6==5,full);
                x2v_hist_put2(packet,r,x,vgetq_lane_u16(v,0),vgetq_lane_u16(v,1));
            }
        }
        x2v_hist_mark_row(packet,r);
    }
    for(int k=begin&~3;k<end;k+=4) for(int i=0;i<2;i++) {
        int r=k+i;
        int w0=r>=begin && r<end;
        int w1=r+2>=begin && r+2<end;
        if(!w0&&!w1)continue;
        const uint16_t *s=src+(size_t)(32+r)*3968+16;
        uint16_t *d=dst+(size_t)r*3968;
        if(r%6==5)pair_line(s,d,m,g,off,1,0,full,w0,w1);
        else if(r%6==3)pair_line(s,d,m,g,off,0,1,full,w0,w1);
        else pair_line(s,d,m,g,off,0,0,full,w0,w1);
    }
}
#endif
