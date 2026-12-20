"""Plateau shortcut only within a verified untapered gate, ARM64."""
from pathlib import Path
import hashlib
import motion_match

GATE = """
    /* Flat raw values alone do not bound post-matrix colour, particularly
     * at high gain. Verify the four children's actual RGB before skipping. */
    if (dst[0]>=249 && dst[1]>=249 && dst[2]>=249 &&
        vminvq_f32(vminq_f32(ch[0],vminq_f32(ch[1],ch[2])))>=.625f*4095.f+.5f &&
        vminvq_f32(vmaxq_f32(ch[0],vmaxq_f32(ch[1],ch[2])))>=4095.5f) {
        unsigned support=0,high=0;
        uint32_t spread=0,minimum=0xffffffffu;
        for (int ph=0;ph<4;ph++) {
            uint32_t lo=vminvq_u32(acc[ph]),hi=vmaxvq_u32(acc[ph]);
            spread=hi-lo>spread?hi-lo:spread;
            minimum=minimum<lo?minimum:lo;
            support+=lo>=4u*65408u;
            high+=lo>=4u*49152u;
        }
        if (spread<=4u*1024u && support>=2 && high>=3 && minimum>=4u*31744u)
            return;
    }
"""


def transform(s):
    assert hashlib.sha256(s.encode()).hexdigest()==motion_match.REVIEWED
    s=motion_match.transform(s)
    mark='\n    dr_shoulder_neon(ch,q);'
    assert s.count(mark)==1
    return s.replace(mark,GATE+mark)


def adapt(src):
    path=Path(src)/'prr_view.c'
    assert not path.is_symlink()
    assert hashlib.sha256((path.parent/'display_shoulder.h').read_bytes()).hexdigest()==motion_match.SHOULDER
    out=transform(path.read_text())
    path.write_text(out)
    return hashlib.sha256(out.encode()).hexdigest()
