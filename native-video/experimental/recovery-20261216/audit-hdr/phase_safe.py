"""Independent chromaticity-aware alternative to the phase-only plateau gate."""
from pathlib import Path
import hashlib
import motion_match

GATE = """
    /* Raw similarity alone misses colour-matrix cancellation at high gain.
     * Only consider the shortcut if the current display result itself is
     * near neutral white, in addition to the same clipped CFA evidence. */
    if (dst[0]>=249 && dst[1]>=249 && dst[2]>=249) {
        unsigned support=0;
        uint32_t spread=0;
        for (int ph=0;ph<4;++ph) {
            uint32_t lo=vminvq_u32(acc[ph]),hi=vmaxvq_u32(acc[ph]);
            spread=hi-lo>spread?hi-lo:spread;
            support+=lo>=4u*65408u;
        }
        if (spread<=4u*1024u && support>=2u) return;
    }
"""


def transform(s):
    assert hashlib.sha256(s.encode()).hexdigest()==motion_match.REVIEWED
    s=motion_match.transform(s)
    mark='    float32x4_t q[4],ch[3]={vdupq_n_f32(v->k0[0])'
    assert s.count(mark)==1
    return s.replace(mark,GATE+mark)


def adapt(src):
    src=Path(src)
    p=src/'prr_view.c'
    assert not p.is_symlink()
    assert hashlib.sha256((src/'display_shoulder.h').read_bytes()).hexdigest()==motion_match.SHOULDER
    out=transform(p.read_text())
    p.write_text(out)
    return hashlib.sha256(out.encode()).hexdigest()
