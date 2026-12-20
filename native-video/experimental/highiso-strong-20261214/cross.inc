/* Four neighbours of the same CFA colour, read only from the owned source.
 * A 3x3 RGB blur would mix colours. A hard edge or a hot outlier rejects the
 * sample; both highlights and the uncorrected histogram are left alone. */
static inline __attribute__((always_inline)) uint16x8_t x2v_cross(
        uint16x8_t a,uint16x8_t c,uint16x8_t b,const uint16_t *s,
        int top_class,int bottom_class,int full,struct x2v_nr m) {
    uint16x8_t l=vextq_u16(a,c,6),r=vextq_u16(c,b,2);
    uint16x8_t u=x2v_nr_load(s-7936,top_class,full);
    uint16x8_t d=x2v_nr_load(s+7936,bottom_class,full);
    uint16x8_t hpk=vmaxq_u16(vabdq_u16(c,l),vabdq_u16(c,r));
    uint16x8_t vpk=vmaxq_u16(vabdq_u16(c,u),vabdq_u16(c,d));
    uint16x8_t lo=vqsubq_u16(c,vdupq_n_u16(m.black));
    uint16x8_t gate=vminq_u16(vdupq_n_u16(m.limit),vsraq_n_u16(vdupq_n_u16(m.base),lo,3));
    uint16x8_t use=vandq_u16(vcltq_u16(vmaxq_u16(hpk,vpk),gate),vcltq_u16(lo,vdupq_n_u16(7328)));
    uint16x8_t mean=vrhaddq_u16(vhaddq_u16(l,r),vhaddq_u16(u,d));
    uint16x8_t out=vrhaddq_u16(mean,vhaddq_u16(mean,c));
    return vbslq_u16(use,out,c);
}
