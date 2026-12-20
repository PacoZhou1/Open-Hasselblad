"""Equal-output variant of near-clipping preservation. Offline only."""
from pathlib import Path
import sys,hashlib,shutil,tempfile,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'audit-hdr'))
import motion_match
def transform(s):
    assert hashlib.sha256(s.encode()).hexdigest()==motion_match.REVIEWED
    hdr=(HERE/'audit-hdr/motion_match.h').read_text()
    hdr=hdr[:hdr.index('static inline void match_near_top8_group')]+'#endif\n'
    start=s.index('static int rows8_neon(')
    s=s[:start]+hdr+s[start:]
    a=s.index('        uint32x4_t part[4][2]={0};')
    b=s.index('        float32x4_t ch[3]',a)
    s=s[:a]+(HERE/'phase_gate.inc').read_text()+s[b:]
    s=s.replace('vpaddq_u32(part[j][0],part[j][1])','vpaddq_u32(sum[j][0],sum[j][1])')
    m='for(int c=0;c<3;c++)o[3*i+c]=v->lut[idx[c][i]];'
    assert s.count(m)==1
    s=s.replace(m,m+'''
        const uint32_t near=(uint32_t)(4.f*X2V_NEAR_LOW);
        if (vmaxvq_u32(hot)>near) {
            uint32_t lanes[4];vst1q_u32(lanes,hot);
            for (int i=0;i<4;i++)if(lanes[i]>near)
                match_near_top8(v,p+8*i,sp,o+3*i);
        }''')
    m='            o += 3;'
    assert s.count(m)==1
    return s.replace(m,'''#if defined(__aarch64__)
            if(s==8) match_near_top8(v,bayer+(size_t)(oy*8)*sp+8*ox,sp,o);
#endif
'''+m)
def adapt(src):
    p=Path(src)/'prr_view.c'
    assert not p.is_symlink()
    assert hashlib.sha256((p.parent/'display_shoulder.h').read_bytes()).hexdigest()==motion_match.SHOULDER
    p.write_text(transform(p.read_text()))
    return hashlib.sha256(p.read_bytes()).hexdigest()

if __name__=='__main__':
    # Same 18-frame control suite and clip hashes. No writes to A9.
    import test_match as suite
    import types
    suite.OUT=suite.OUT.parent/'phase-gate'
    suite.OUT.mkdir(exist_ok=True)
    suite.motion_match=types.SimpleNamespace(adapt=adapt)
    suite.main()
