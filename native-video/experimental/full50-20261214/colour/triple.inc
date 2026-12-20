/* Alternative three-tap RB only. Keep ISO threshold, full highlight pass
 * and exact integer units; reduce guarded neighbourhood radius by half. */
static inline uint16x8_t x2v_nr_mix(uint16x8_t a,uint16x8_t c,uint16x8_t b,struct x2v_nr m){
    uint16x8_t l=vextq_u16(a,c,7),r=vextq_u16(c,b,1);
    uint16x8_t diff=vmaxq_u16(vabdq_u16(c,l),vabdq_u16(c,r));
    uint16x8_t signal=vqsubq_u16(c,vdupq_n_u16(m.black));
    uint16x8_t threshold=vminq_u16(vdupq_n_u16(m.limit),vsraq_n_u16(vdupq_n_u16(m.base),signal,3));
    uint16x8_t ok=vandq_u16(vcltq_u16(diff,threshold),vcltq_u16(signal,vdupq_n_u16(7328)));
    return vbslq_u16(ok,vrhaddq_u16(vhaddq_u16(l,r),c),c);
}
#endif
