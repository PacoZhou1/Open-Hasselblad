"""Optional playback-only area resize. Four-pixel scale is unchanged."""
from make_player import HERE,one

def accelerate(src,name):
    assert name in ('stream2','stream3')
    f=src/'prr_view.c'
    s=f.read_text()
    k='#define PV4_AHEAD'
    s=one(s,k,(HERE/'rows8.inc').read_text()+'\n'+k)
    s=one(s,'        if (s == 4) {','''        if (s == 8) {
            ox=rows8_neon(v,bayer+(size_t)(oy*8)*sp,sp,o);
            o += ox*3;
        } else if (s == 4) {''')
    f.write_text(s)
