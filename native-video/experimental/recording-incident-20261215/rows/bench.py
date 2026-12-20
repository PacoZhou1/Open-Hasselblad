"""Compare bit-identical variants. No camera API, no actual images or private cal."""
from pathlib import Path
import json,os,subprocess,tempfile,sys,hashlib,shutil
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
EX=ROOT/'native-video/experimental'
SRC=EX/'prores-raw-encoder'
SYS=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64'
P=ROOT/'local-verification/remaining-20261214/integrated/30'
OUT=ROOT/'local-verification/recording-incident-20261215/rows'
FUS=EX/'30fps-fix-20261117h/histogram/fused-prototype-i'
PINNED=EX/'x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder'
def variants():
    receipt=json.loads((P/'receipt.json').read_text())
    for name in ('noise.h','nr_rows.h','noise_table.h'):
        assert hashlib.sha256((P/name).read_bytes()).hexdigest()==receipt['headers'][name]
    noise=(P/'noise.h').read_text();row=(P/'nr_rows.h').read_text()
    yield 'baseline',noise,row
    # Compare diff against both native neighbours and an extra saturated
    # ramp instead of merging two masks. For s>=7328-limit, limit<=928,
    # base>=140, and s<=7327 imply limit-(7328-s)<base+floor(s/8).
    begin=noise.index('    uint16x8_t ok=')
    end=noise.index('    uint16x8_t v=vrhadd',begin)
    gate=noise[:begin]+'''    uint16x8_t peak=vmaxq_u16(near,far);
    uint16x8_t edge=vqsubq_u16(c,vdupq_n_u16((uint16_t)(m.black+7328-m.limit)));
    uint16x8_t ok=vcltq_u16(vmaxq_u16(peak,edge),threshold);
'''+noise[end:]
    yield 'ramp',gate,row
    a=row.index('    for (int x=8;x<3880;x+=32)')
    b=row.index('    vst1q_u16(d+3880',a)
    seq='''    #pragma clang loop unroll_count(2)
    for (int x=8;x<3880;x+=8) {
        uint16x8_t c1=x2v_nr_load(s+x+8,cls,full);
        uint16x8_t v=x2v_nr_mix(a,c,c1,m);
        vst1q_u16(d+x,x2v_nr_lin(v,g,off));
        a=c;c=c1;
    }
'''
    for n,head in [(2,noise),(4,noise),(2,gate),(4,gate)]:
        yield ('plain' if head==noise else 'ramp')+str(n),head,row[:a]+seq.replace('count(2)',f'count({n})')+row[b:]
    for n,head in [(128,noise),(256,gate),(448,gate)]:
        yield 'ahead'+str(n),head,row.replace('320',str(n))
def build(target,out,folder):
    jobs=list(variants())
    decl=''.join(f'extern void {name}(const uint16_t *,uint16_t *,unsigned,float);\n' for name,_,_ in jobs)
    decl+='static void (*const runs[])(const uint16_t *,uint16_t *,unsigned,float)={'+','.join(k[0] for k in jobs)+'};\n'
    decl+='static const char *names[]={'+','.join(json.dumps(k[0]) for k in jobs)+'};\n'
    (folder/'runs.h').write_text(decl)
    sysflags=[] if not target else ['-target','aarch64-linux-gnu','-mtune=cortex_a55','-fPIE','-fno-stack-protector','-fno-builtin-memcmp','-fvisibility=hidden']
    cc=[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc'] if target else ['clang']
    opt=['-O2','-D_GNU_SOURCE','-Wall','-Werror','-std=c11','-I',folder,'-I',PINNED,'-I',FUS,'-I',P]
    objects=[]
    for name,noise,row in jobs:
        d=folder/name;d.mkdir()
        (d/'nr_rows.h').write_text(row)
        (d/'noise.h').write_text(noise)
        prog=(EX/'full50-20261214/nr_bench.c').read_text()
        prog=prog.replace('unsigned iso)','unsigned iso,float black)').replace('float black=4056.6566467f;','').replace('r<2912','r<ROWS')
        (d/'kernel.c').write_text(prog)
        o=d/'kernel.o'
        subprocess.run([*cc,*sysflags,*opt,'-DCALL='+name,'-DROWS='+('384' if target else '2912'),'-c',d/'kernel.c','-o',o],check=True)
        objects.append(o)
    if target:
        for src in (SRC/'start.c',HERE/'run.c'):
            o=folder/(src.stem+'.o')
            subprocess.run([*cc,*sysflags,*opt,'-DROWS=384','-c',src,'-o',o],check=True)
            objects.append(o)
        subprocess.run([*cc[:3],'ld.lld','-m','aarch64linux','-pie','--entry=_start','--gc-sections',
            '--dynamic-linker=/system/bin/linker64','-z','now','-z','relro','--allow-shlib-undefined',
            *objects,SYS/'libc.so',SYS/'libm.so','-o',out],check=True)
    else:
        subprocess.run([*cc,*opt,'-DROWS=2912',HERE/'run.c',*objects,'-o',out],check=True)
if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    for key in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[key]=str(ROOT/'local-verification/dr-curve-20261214'/key.lower())
    with tempfile.TemporaryDirectory() as d:
        dest=Path(d)/'verify'
        build(False,dest,Path(d))
        r=subprocess.run([dest],capture_output=True,check=True,text=True)
        print(r.stdout.splitlines()[0])
        (OUT/'host-results.txt').write_text(r.stdout)
    with tempfile.TemporaryDirectory() as d:
        build(True,OUT/'bench',Path(d))
        print('built',hashlib.sha256((OUT/'bench').read_bytes()).hexdigest())
