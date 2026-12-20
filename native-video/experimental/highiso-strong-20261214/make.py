"""Build a reversible variant from the QA source for each readout. Offline only."""
import sys, json, shutil, subprocess, re
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
Q=HERE.parent/'quality-20261214'
M=HERE.parent/'full50-20261214'
OUT=ROOT/'local-verification/remaining-20261214'
sys.path[:0]=[str(Q),str(HERE.parent/'throughput-20261214')]
from make_quality import elf_abi,sha,one,OEM,SN,baseline
from build import room
FUS=HERE.parent/'30fps-fix-20261117h/histogram/fused-prototype-i'
ENC=SN/'prores-raw-encoder'
PINS={24:'4693d00a3fa5f318bbb91f8fb21bde2ce712df63173cd7fd2b7c81953c643e14',
      25:'88cc197ca5430582184f2edfb26f20150e8e9ec7c166ae3da174506af222c5d3',
      30:'84199ca9e2758fcf5ef4ccd75b1a57a17363b192729f01d079490ac5253cdb94'}

def configure(base,out,fps):
    for f in base.glob('*.h'):shutil.copyfile(f,out/f.name)
    s=(base/'noise.h').read_text()
    s=s[:s.index('static inline uint16x8_t x2v_nr_mix')]+'#endif\n'
    s=one(s,'q[0]*3u,176u','q[0]*5u,685u')
    s=one(s,'q[1]+q[1]/8u,312u','q[1]*2u,928u')
    (out/'noise.h').write_text(s)
    s=(base/'nr_rows.h').read_text()
    start='static inline __attribute__((always_inline)) void x2v_nr_line'
    s=one(s,start,(HERE/'cross.inc').read_text()+start)
    s=one(s,'off,int cls,int full) {','off,int cls,int full,int up,int down) {')
    for n,expr in enumerate(('a,c,c1','c,c1,c2','c1,c2,c3','c2,c3,c4')):
        s=one(s,'x2v_nr_mix('+expr+',m)',f'x2v_cross({expr},s+x+{8*n},up,down,full,m)')
    # Keep the OB and horizontal/vertical margins outside the filter.
    # Each class is a compile-time constant on the hot inner loop.
    s=one(s,'''        if(cls)x2v_nr_line(s,d,m,g,off,1,full);
        else x2v_nr_line(s,d,m,g,off,0,full);''','''        if(r<2 || r>=2910) {
            for(int x=0;x<3888;x+=8)
                vst1q_u16(d+x,x2v_nr_lin(x2v_nr_load(s+x,cls,full),g,off));
        } else if(cls) x2v_nr_line(s,d,m,g,off,1,full,0,0);
        else if(r%6==1) x2v_nr_line(s,d,m,g,off,0,full,1,0);
        else if(r%6==3) x2v_nr_line(s,d,m,g,off,0,full,0,1);
        else x2v_nr_line(s,d,m,g,off,0,full,0,0);''')
    (out/'nr_rows.h').write_text(s)
    if fps!=30:return
    # Keep the DPC test exact. Its old 800-code fast rejection relied on
    # a much weaker filter. Remove it instead of guessing a new bound.
    shutil.copyfile(HERE/'local_mix.h',out/'local_mix.h')
    s=(base/'input_dpc.h').read_text()
    s=s[:s.index('        /* Each change')] + s[s.index('        v=g50_filtered'):]
    # On a rejected centre the surrounding points are no more than 696
    # codes away from the originals. When both are filtered the bound
    # is 1392 and actual valid scale <1.16, so a non-max cannot hit 2048.
    for suffix,y in [('v','y'),('l','y'),('r','y'),('t','y-2'),('b','y+2'),
                     ('ul','y-2'),('ur','y-2'),('dl','y+2'),('dr','y+2')]:
        s,n=re.subn(r'(g50_filtered\([^()]*?,)'+suffix+r'\)',r'\g<1>'+y+','+suffix+')',s)
        assert n==1
    (out/'input_dpc.h').write_text(s)
    s=one((base/'dependents.h').read_text(),',0,x,v);',',0,x,other,v);')
    (out/'dependents.h').write_text(s)

def make(fps):
    tag='fast4' if fps==30 else 'fast3'
    base=ROOT/'local-verification/quality-20261214'/tag/str(fps)
    out=OUT/'cross'/str(fps)
    if (out/'staged').exists():raise ValueError('sealed')
    out.mkdir(exist_ok=True,parents=True)
    ref=base/f'quality{fps}.so'
    j=json.loads((base/'receipt.json').read_text())
    assert not j['probe'] and sha(ref)==j['sha256']==PINS[fps]
    assert j['base']==baseline(fps)[1]['sha256']
    configure(base,out,fps)
    s=(base/'resident.c').read_text()
    if fps==30:
        s=room(s)
        assert s==(OUT/'nrslot'/'resident.c').read_text()
    src=out/'resident.c';src.write_text(s)
    cc,_,ld=j['commands']
    old=cc[-1]
    assert ld.count(old)==1 and cc[-3]==str(base/'resident.c')
    cc[-3]=str(src)
    cc[-1]=str(out/'resident.o')
    cc[cc.index('-I'):cc.index('-I')]=['-I',str(out)]
    ld[ld.index(old)]=cc[-1]
    dest=out/ref.name
    ld[-1]=str(dest)
    for cmd in (cc,ld):subprocess.run(cmd,check=True,cwd=ROOT)
    assert elf_abi(ref)==elf_abi(dest)
    assert b'/quality.bin' not in dest.read_bytes()
    receipt=dict(base=sha(ref),sha256=sha(dest),elf_abi_match=True,tag='cross',fps=fps,
        nr='v14-still2-cross',source=sha(src),headers={p.name:sha(p) for p in out.glob('*.h')},
        commands=[cc,ld])
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(fps,sha(dest)[:14],dest.stat().st_size,flush=True)
if __name__=='__main__':
    for fps in (30,25,24):make(fps)
