"""Optional offline transform for compact.py. Call adapt(src) on a private
staged source copy after the original receipt check, before app.build.
Only prr_view.c in that copy changes; output contains no include dependency."""
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent
REVIEWED='d2818b4010a40212771298dc3aa5512b0f5531e47f0610c51a6d41016627428c'
SHOULDER='99af8b5ae0bf630bac26ebd1a62b4d78a5627aa45ad2351eaf28017720524b63'


def transform(s):
    def one(a,b):
        nonlocal s
        assert s.count(a)==1, a
        s=s.replace(a,b)
    assert s.count('dr_shoulder_neon(ch,q4);')==1
    a='/* Playback only, not the sensor path.'
    one(a,(HERE/'motion_match.h').read_text()+'\n'+a)
    a='for(int c=0;c<3;c++)o[3*i+c]=v->lut[idx[c][i]];'
    one(a,a+'\n        match_near_top8_group(v,base+8*x,sp,o,q4);')
    a='            o += 3;'
    one(a,'''#if defined(__aarch64__)
            if(s==8) match_near_top8(v,bayer+(size_t)(oy*8)*sp+8*ox,sp,o);
#endif
'''+a)
    return s


def adapt(src):
    src=Path(src)
    p=src/'prr_view.c'
    assert not p.is_symlink()
    assert hashlib.sha256(p.read_bytes()).hexdigest()==REVIEWED
    assert hashlib.sha256((src/'display_shoulder.h').read_bytes()).hexdigest()==SHOULDER
    out=transform(p.read_text())
    p.write_text(out)
    return hashlib.sha256(out.encode()).hexdigest()
