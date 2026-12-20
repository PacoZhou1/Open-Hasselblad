"""Derive an isolated display core from the reviewed livewatch source, never modify it."""
from pathlib import Path
import hashlib
import re
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
EXP=HERE.parents[1]
LOCAL=ROOT/'local-verification'
OUT=LOCAL/'drive-hdr-20261217/monitor'
RELEASE=LOCAL/'recovery-20261216'
LIVE=EXP/'recovery-20261216/audit-af/dr-sensor/livewatch'
ROLL=HERE.parent/'rolloff'
PRE=EXP/'prores-raw-encoder'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def once(s,a,b):
    if s.count(a)!=1: raise ValueError(repr(a[:80]))
    return s.replace(a,b)


def core(folder):
    s=(LIVE/'livewatch.c').read_text()
    s=s[s.index('#include <stdint.h>'):]
    s=once(s,'int lw_sample(', 'static int lw_sample(')
    s=once(s,'int lw_render(', 'static int lw_render(')
    s=once(s,'void lw_lut(', 'static void lw_lut(')
    s=once(s,'stride*2912 || capacity<4*N','stride*8 || capacity<4*W')
    s=once(s,'for(int y=0;y<H;y++)','for(int y=0;y<1;y++)')
    a=s.index('        float fraction=');b=s.index('        if(q[0]',a)
    s=s[:a]+'''        struct x2v_roll roll=x2v_roll_fast(&mon_curve,z);
        float fraction=roll.scale,fade=0.f;
        uint8_t gain=(uint8_t)lrintf(255.f*roll.gain);
'''+s[b:]
    s='#include "x2v_rolloff.h"\nstatic struct x2v_roll_lut mon_curve;\n'+s
    h=(LIVE/'handoff.h').read_text()
    s+=h[h.index('enum { LW_FREE'):h.index('static int lw_offer(')]+h[h.index('static int lw_fresh('):]
    s=once(s,'    float m[12];','    uint64_t wall_ms;\n    float m[12];')
    s=re.sub(r'\b(W|H|N|peak|clip|dot|p3|rgb709)\b',r'mon_\1',s)
    (folder/'sample.inc').write_text(s)
    # Same source-site repair as the receiver. Use local tile coordinates,
    # but preserve the true absolute candidate row for phase decisions.
    path=RELEASE/'receivers/24/raster_plan.h'
    a=path.read_text()
    a=a[a.index('static inline unsigned largest'):a.index('static inline int source_repair(')]
    a=once(a,'source_plan(const uint16_t *raster,size_t stride,size_t samples,',
           'mon_plan(const uint16_t *raster,size_t stride,unsigned origin,unsigned height,unsigned iso,')
    a=once(a,'samples/stride<X2V_DPC_H','height<8')
    a=once(a,'if(x<2||','if(y<origin+2 || y+2>=origin+height || x<2||')
    a=once(a,'        const uint16_t *p=raster+y*stride+x,*u=raster+(y-top)*stride+x,*d=raster+(y+bot)*stride+x;',
           '''        if(y<origin+top || y+bot>=origin+height)return -1;
        const uint16_t *p=raster+(y-origin)*stride+x,*u=p-top*stride,*d=p+bot*stride;''')
    a=a.replace('largest(','mon_largest(').replace('shadow_frame_iso','iso')
    a=once(a,'#if X2V_TRIAL_SHADOW','#if 1')
    (folder/'patches.inc').write_text(a)
