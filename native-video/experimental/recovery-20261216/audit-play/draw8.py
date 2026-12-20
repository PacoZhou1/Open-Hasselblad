"""Optional C source transform for the A9 8x CPU renderer, off by default."""
from hashlib import sha256
from pathlib import Path

HERE=Path(__file__).resolve().parent
A9_VIEW='d2818b4010a40212771298dc3aa5512b0f5531e47f0610c51a6d41016627428c'


def adapt(s, enabled=False):
    if not enabled:
        return s
    if sha256(s.encode()).hexdigest()!=A9_VIEW:
        raise ValueError('8x trial requires the exact A9 prr_view.c')
    a=s.index('static int rows8_neon(')
    b=s.index('        dr_shoulder_neon(ch,q4);',a)
    return s[:a]+(HERE/'draw8.inc').read_text()+'\n'+s[b:]
