"""Isolated G50 optimization. Output identical for the same input, no new tuning table."""
def install(out,one):
    p=out/'noise.h'
    s=p.read_text()
    a=s.index('    uint16x8_t use=')
    b=s.index('\n}',a)
    p.write_text(s[:a]+'''    /* Max gate is 312. When c > black+7328-limit the gate is
     * necessarily at limit (7016/16 > 312). Fold the highlight veto
     * into the local maximum using the exact unsigned difference. */
    uint16x8_t shoulder=vqsubq_u16(c,vdupq_n_u16(m.black+7328-m.limit));
    uint16x8_t use=vcltq_u16(vmaxq_u16(peak,shoulder),t);
    /* floor((L+R+6*C+4)/8) = RHADD(HADD(HADD(L,R),C),C).
     * Discarded low bits are below every later rounding boundary.
     * No u16 overflow and no signed wrapping in bright regions. */
    uint16x8_t v=vrhaddq_u16(vhaddq_u16(vhaddq_u16(l,r),c),c);
    return vbslq_u16(use,v,c);'''+s[b:])
    h=out/'nr_rows.h'
    t=h.read_text()
    t=one(t,'    for (int x=8;x<3880;x+=8) {','''    #pragma clang loop unroll_count(4)
    for (int x=8;x<3880;x+=8) {
        if(cls && !(x&31) && x<3888-160) {
            __builtin_prefetch(s+x-7936+160);
            __builtin_prefetch(s+x+7936+160);
        }''')
    h.write_text(t)

def contiguous(out,one):
    """Variant for the full-height test only. Match warmup to the non-NR path."""
    h=out/'nr_rows.h'
    s=h.read_text()
    a=s.index('    #pragma clang loop unroll_count(4)')
    b=s.index('    vst1q_u16(d+3880,',a)
    h.write_text(s[:a]+'''    /* (3880-8)/32 = 121 complete blocks. Preserve the eight edge
     * pixels on each side. No pointer outside a valid input/output row. */
    for (int x=8;x<3880;x+=32) {
        if (x<3888-320) {
            if(cls) {
                __builtin_prefetch(s+x-7936+320,0,2);
                __builtin_prefetch(s+x+7936+320,0,2);
            }
            if(!cls || !full) __builtin_prefetch(s+x+320,0,2);
            __builtin_prefetch(d+x+320,1,2);
        }
        uint16x8_t c1=x2v_nr_load(s+x+8,cls,full);
        uint16x8_t c2=x2v_nr_load(s+x+16,cls,full);
        uint16x8_t c3=x2v_nr_load(s+x+24,cls,full);
        uint16x8_t c4=x2v_nr_load(s+x+32,cls,full);
        uint16x8_t m0=x2v_nr_mix(a,c,c1,m);
        uint16x8_t m1=x2v_nr_mix(c,c1,c2,m);
        uint16x8_t m2=x2v_nr_mix(c1,c2,c3,m);
        uint16x8_t m3=x2v_nr_mix(c2,c3,c4,m);
        vst1q_u16(d+x,x2v_nr_lin(m0,g,off));
        vst1q_u16(d+x+8,x2v_nr_lin(m1,g,off));
        vst1q_u16(d+x+16,x2v_nr_lin(m2,g,off));
        vst1q_u16(d+x+24,x2v_nr_lin(m3,g,off));
        a=c3;
        c=c4;
    }
'''+s[b:])
