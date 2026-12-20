"""Bench-only skip for a locally flat plateau with at least two fully clipped phases."""
from pathlib import Path
import sys, hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'audit-hdr'))
import motion_match
GATE='''
    // One lane per 4x4 child. Require the SAME two sensor phases to be
    // on the flat top everywhere, not just high mean luma at the parent.
    uint32_t spread=0; unsigned support=0;
    for (int ph=0;ph<4;ph++) {
        uint32_t lo=vminvq_u32(acc[ph]),hi=vmaxvq_u32(acc[ph]);
        spread=hi-lo>spread?hi-lo:spread;
        support+=lo>=4u*65408u;
    }
    if (spread<=4u*1024u && support>=2u)return;
'''
def transform(s):
    s=motion_match.transform(s)
    a='    float32x4_t q[4],ch[3]={vdupq_n_f32(v->k0[0])'
    assert s.count(a)==1
    return s.replace(a,GATE+a)
def adapt(src):
    p=Path(src)/'prr_view.c'
    assert not p.is_symlink()
    p.write_text(transform(p.read_text()))
    return hashlib.sha256(p.read_bytes()).hexdigest()
if __name__=='__main__':
    import test_match as suite, motion_fast
    suite.OUT=suite.OUT.parent/'phase-flat';suite.OUT.mkdir(exist_ok=True)
    motion_fast.adapt=adapt
    suite.main(True)
