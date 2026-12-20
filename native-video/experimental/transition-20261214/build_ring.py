"""Compile-only disk-stall test variant. No deployment, drops build objects."""
from test_ring import parent,sha,HERE,B
from init_rates import ROOT,TRIAL,read,elf_abi,one
from timed import FE
from elftools.elf.elffile import ELFFile
from pathlib import Path
import os,tempfile,subprocess,json

def compile_one(tmp,fps):
    base=B/'integrated'/str(fps)
    d=parent(fps)
    original=(d/'resident.c').read_text()
    code=one(original,'#define RING_BYTES (32u << 20)','#include "ring.inc"')
    start=code.index('        if (!e && !S.ring && posix_memalign(')
    end=code.index('        if (!e) e = pthread_create(&th, NULL, harvest_thread',start)
    assert 'mlock(S.ring, RING_BYTES)' in code[start:end]
    code=code[:start]+r'''        if (!e && !S.ring) {
            const char *opt=getenv("X2V_RING_TEST64");
            e=allocate_ring(&S.ring,opt && !strcmp(opt,"1"));
            fprintf(stderr,"X2V_RING bytes=%zu rc=%d\n",e?(size_t)0:active_ring_bytes,e);
        }
'''+code[end:]
    tmp.mkdir()
    src=tmp/'resident.c';src.write_text(code)
    out=tmp/f'quality{fps}.so'
    rec=read(base/'receipt.json')
    cc,link=rec['commands']
    assert all(sha(base/h)==sig for h,sig in rec['headers'].items())
    for cmd in (cc,link):
        assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    assert Path(cc[-3])==base/'resident.c' and Path(cc[-1])==base/'resident.o'
    if fps!=30:
        idx=next(i for i,c in enumerate(link) if c.endswith('16-fps_guard_session.c.o'))
        link[idx]=str(TRIAL/str(fps)/'guard.o')
    link[link.index(cc[-1])]=str(tmp/'resident.o')
    cc[-3]=str(src);cc[-1]=str(tmp/'resident.o');link[-1]=str(out)
    idx=cc.index('-I')
    cc[idx:idx]=['-I',str(HERE),'-I',str(d),'-I',str(base),'-I',str(FE)]
    for cmd in (cc,link):
        subprocess.run(cmd,cwd=ROOT,check=True)
    old=elf_abi(d/out.name);new=elf_abi(out)
    assert old[:2]==new[:2]
    more=sorted(set(new[2])-set(old[2]))
    libc=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64/libc.so'
    if more:
        with libc.open('rb') as fd:
            syms={s.name for s in ELFFile(fd).get_section_by_name('.dynsym').iter_symbols() if s['st_shndx']!='SHN_UNDEF'}
        assert not set(more)-syms,more
    return dict(parent=sha(d/out.name),source=sha(src),product=sha(out),imports=more)
def run():
    assert read(HERE/'ring-test.json')['policy']==sha(HERE/'ring.inc')
    for key in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[key]=str(ROOT/'local-verification/dr-curve-20261214'/key.lower())
    with tempfile.TemporaryDirectory() as td:
        result={fps:compile_one(Path(td)/str(fps),fps) for fps in (30,24,25)}
        print('cross-check imports:',{i:r['imports'] for i,r in result.items()})
        (HERE/'ring-compile.json').write_text(json.dumps(dict(stage='compile only; default OFF; not in Q',
          policy=sha(HERE/'ring.inc'),results=result),indent=2)+'\n')
if __name__=='__main__':run()
