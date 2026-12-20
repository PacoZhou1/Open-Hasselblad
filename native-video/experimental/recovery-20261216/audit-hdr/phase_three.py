"""Conservative three-phase shortcut. Experimental, no device operation."""
from pathlib import Path
import hashlib
import motion_match

GATE="""
    /* Both greens plus R or B clipped in every child. Keep the last
     * channel above the low-phase rolloff. Only skip already-white areas. */
    if (dst[0]>=249 && dst[1]>=249 && dst[2]>=249) {
        const int *phase=bayer_pos[v->bayer];
        const uint32x4_t g=vminq_u32(acc[phase[1]],acc[phase[2]]);
        const uint32_t rmin=vminvq_u32(acc[phase[0]]),bmin=vminvq_u32(acc[phase[3]]);
        if (vminvq_u32(g)>=4u*65408u && (rmin>=4u*65408u || bmin>=4u*65408u) &&
            rmin>=4u*31744u && bmin>=4u*31744u &&
            vmaxvq_u32(acc[phase[0]])-rmin<=4096u && vmaxvq_u32(acc[phase[3]])-bmin<=4096u)
            return;
    }
"""


def transform(s):
    assert hashlib.sha256(s.encode()).hexdigest()==motion_match.REVIEWED
    s=motion_match.transform(s)
    mark='    float32x4_t q[4],ch[3]={vdupq_n_f32(v->k0[0])'
    assert s.count(mark)==1
    return s.replace(mark,GATE+mark)


def adapt(src):
    p=Path(src)/'prr_view.c'
    assert not p.is_symlink()
    assert hashlib.sha256((p.parent/'display_shoulder.h').read_bytes()).hexdigest()==motion_match.SHOULDER
    out=transform(p.read_text())
    p.write_text(out)
    return hashlib.sha256(out.encode()).hexdigest()
