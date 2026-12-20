/* Eight original sensor rows map to one moving preview row. Keep the
 * four individual 4x4 sensor-phase sums long enough to test the real
 * clipping predicate. Testing an 8x8 mean would lose small bright pixels. */
        const uint16_t *p=base+(size_t)8*x;
        if (x+24<=v->out_w)
            for(unsigned r=0;r<8;r++)__builtin_prefetch(p+(size_t)r*sp+144);
        uint32x4_t sum[4][2],top[2];
        for(int half=0;half<2;half++) {
            uint32x4_t mx=vdupq_n_u32(0);
            for(int j=0;j<2;j++) {
                const uint16_t *r=p+half*16+j*sp;
                uint16x8x2_t a=vld2q_u16(r),b=vld2q_u16(r+2*sp);
                uint16x8x2_t c=vld2q_u16(r+4*sp),d=vld2q_u16(r+6*sp);
                for(int phase=0;phase<2;phase++) {
                    uint32x4_t u=vpadalq_u16(vpaddlq_u16(a.val[phase]),b.val[phase]);
                    uint32x4_t l=vpadalq_u16(vpaddlq_u16(c.val[phase]),d.val[phase]);
                    sum[2*j+phase][half]=vaddq_u32(u,l);
                    mx=vmaxq_u32(mx,vmaxq_u32(u,l));
                }
            }
            top[half]=mx;
        }
        uint32x4_t hot=vpmaxq_u32(top[0],top[1]);
