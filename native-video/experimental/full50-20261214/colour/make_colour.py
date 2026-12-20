"""G50 analogue of the D30 FIR; pair a red and blue lane test with a
complete fallback, not an installable profile. Never changes the rate graph."""
from pathlib import Path
import ctypes as ct,sys,shutil,json,re,subprocess,time
import numpy as np
HERE=Path(__file__).resolve().parent
F=HERE.parent
sys.path.insert(0,str(F))
from build import ROOT,SNAP,OUT,one,sha,FUS,elf_abi
B=ROOT/'local-verification/remaining-20261214'
BASE=OUT/'ticketicsdepnrtailfaira55exactrow'
TAG='g50colour'
DEST=B/TAG
FIR=B/'fir'/'30'
PIN='e469ced8ed8ccde1b23413e5042bc6c1511916bf22f718b2398c845de97746d4'
def prepare(taps=5):
    if taps not in (3,5):raise ValueError('unsupported kernel')
    TAG='g50triplet' if taps==3 else 'g50colour'
    DEST=B/TAG
    j=json.loads((BASE/'receipt.json').read_text())
    assert j['sha256']==sha(BASE/'g50.so')==PIN and j['monitor']==25 and j['driver']==20
    assert j['conf']==sha(BASE/'view.conf') and j['output']==[3888,2912,50]
    assert sha(FIR/'quality30.so')==json.loads((FIR/'receipt.json').read_text())['sha256'] and sha(FIR/'quality30.so').startswith('10491c8bb5a1ba')
    DEST.mkdir(exist_ok=True)
    assert not (DEST/'staged').exists()
    for f in BASE.iterdir():
        if f.suffix in ('.h','.inc') or f.name in ('view.conf','resident.c'):shutil.copyfile(f,DEST/f.name)
    for k in ('input_dpc.h','dependents.h','local_mix.h','noise.h'):
        shutil.copyfile(FIR/k,DEST/k)
    shutil.copyfile(F/'row_dpc.h',DEST/'row_dpc.h')
    hdr=(FIR/'noise.h').read_text()
    hdr=one(hdr,'vextq_u16(a,c,6),r=vextq_u16(c,b,2)', 'vextq_u16(a,c,7),r=vextq_u16(c,b,1)')
    hdr=one(hdr,'vextq_u16(a,c,4),q=vextq_u16(c,b,4)', 'vextq_u16(a,c,6),q=vextq_u16(c,b,2)')
    if taps==3:
        hdr=hdr[:hdr.index('/* Five samples')]+(HERE/'triple.inc').read_text()
    (DEST/'noise.h').write_text(hdr)
    local=one((FIR/'local_mix.h').read_text(),'(void)y; if(!n.iso||x<8||x>=3880)',
              'if(!n.iso||x<16||x>=3872||((x^y)&1))')
    if taps==3:
        local=local[:local.index('    unsigned t=g50_sample')]+'''    if((a>v?a-v:v-a)>=gate||(b>v?b-v:v-b)>=gate)return v;
    return ((a+b)/2+v+1)/2;
}
#endif
'''
    (DEST/'local_mix.h').write_text(local)
    rows=(FIR/'nr_rows.h').read_text()
    rows=rows[:rows.index('static inline __attribute__')]+(HERE/'line.inc').read_text()+rows[rows.index('static inline void x2v_nr_rows'):]
    rows=one(rows,'''        if(cls)x2v_nr_line(s,d,m,g,off,1,full);
        else x2v_nr_line(s,d,m,g,off,0,full);''','''        if(cls)rb_line(s,d,1,full,1,m,g,off);
        else if(r&1)rb_line(s,d,0,full,1,m,g,off);
        else rb_line(s,d,0,full,0,m,g,off);''')
    (DEST/'nr_rows.h').write_text(rows)
    cc,ld=[cmd.copy() for cmd in j['commands'][-2:]]
    obj=cc[-1]
    ix=cc.index('-I')
    cc[ix:ix]=['-I',str(DEST)]
    cc[cc.index('-c')+1]=str(DEST/'resident.c')
    cc[-1]=str(DEST/'resident.o')
    assert ld.count(obj)==1
    ld[ld.index(obj)]=cc[-1]
    target=DEST/'g50.so'
    ld[-1]=str(target)
    for cmd in (cc,ld):subprocess.run(cmd,check=True,cwd=ROOT)
    assert elf_abi(target)==elf_abi(BASE/'g50.so')
    assert all(raw in target.read_bytes() for raw in [b'applied=50/1',b'MODE21_G50_V1',b'X2V_MODE21_G_50FPS'])
    j.update(sha256=sha(target),base=PIN,tag=TAG,commands=j['commands'][:-2]+[cc,ld],host_only=True)
    (DEST/'receipt.json').write_text(json.dumps(j,indent=2)+'\n')
    print(j['output'],j['monitor'],j['sha256'][:14],flush=True)
if __name__=='__main__':prepare(3 if '--triple' in sys.argv else 5)
