/* Five samples of the same CFA colour. Read each 8-pixel group once.
 * Veto a whole neighbourhood if it crosses a strong edge or hot point. */
static inline uint16x8_t x2v_nr_mix(uint16x8_t a,uint16x8_t c,uint16x8_t b,struct x2v_nr m){
    uint16x8_t l=vextq_u16(a,c,6),r=vextq_u16(c,b,2);
    uint16x8_t p=vextq_u16(a,c,4),q=vextq_u16(c,b,4);
    uint16x8_t near=vmaxq_u16(vabdq_u16(c,l),vabdq_u16(c,r));
    uint16x8_t far=vmaxq_u16(vabdq_u16(c,p),vabdq_u16(c,q));
    uint16x8_t signal=vqsubq_u16(c,vdupq_n_u16(m.black));
    uint16x8_t threshold=vminq_u16(vdupq_n_u16(m.limit),vsraq_n_u16(vdupq_n_u16(m.base),signal,3));
    uint16x8_t ok=vandq_u16(vcltq_u16(vmaxq_u16(near,far),threshold),vcltq_u16(signal,vdupq_n_u16(7328)));
    uint16x8_t v=vrhaddq_u16(vhaddq_u16(l,r),vrhaddq_u16(vhaddq_u16(p,q),c));
    return vbslq_u16(ok,v,c);
}
