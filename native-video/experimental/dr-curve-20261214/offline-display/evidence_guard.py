"""Derive an OPTIONAL, source-aware display guard; never edits the shared C header.

Uses existing 64512..65408 thresholds. A fade requires at least one CFA phase
actually entering that near-ceiling band. This is a display heuristic, not proof
of physical sensor saturation. No camera/app writes or scene-trained parameters.
"""
import hashlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
PIN='a4e4109f4ed855c0d4bbb7c1c7409c1c99dea499e59f17158ee1a04db169c357'


def derive(src,dest):
    original=(src/'display_shoulder.h').read_text()
    assert hashlib.sha256(original.encode()).hexdigest()==PIN,'unreviewed source header'
    # Pin the exact two program points; leave all shoulder, thresholds and
    # four-phase colour checks unchanged.
    before='return (partial+(1.f-partial)*full)*dr_smooth(peak,X2V_DISPLAY_KNEE,1.f);'
    after='return (partial+(1.f-partial)*full)*dr_smooth(peak,X2V_DISPLAY_KNEE,1.f)\n        *dr_smooth(q[3],X2V_NEAR_LOW,X2V_NEAR_TOP);'
    vbefore='t=vmulq_f32(t,dr_smooth4(peak,k*4095.f+.5f,4095.5f));'
    vafter=vbefore+'''\n        const float32x4_t maxphase=vmaxq_f32(vmaxq_f32(sums[0],sums[1]),vmaxq_f32(sums[2],sums[3]));
        t=vmulq_f32(t,dr_smooth4(maxphase,4.f*X2V_NEAR_LOW,4.f*X2V_NEAR_TOP));'''
    assert original.count(before)==1 and original.count(vbefore)==1
    header=original.replace(before,after).replace(vbefore,vafter)
    dest.mkdir(parents=True,exist_ok=True)
    for path in src.iterdir():
        target=dest/path.name
        if path.name=='display_shoulder.h':continue
        if not target.exists():target.symlink_to(path)
    (dest/'display_shoulder.h').write_text(header)
    return dict(input_header_sha256=hashlib.sha256(original.encode()).hexdigest(),
                output_header_sha256=hashlib.sha256(header.encode()).hexdigest(),
                near_ceiling_only=True,thresholds_inherited=[64512,65408],
                source_colour_preserving_below_64512=True,
                stage='Optional decoded-Bayer-aware display only; not installed.')
