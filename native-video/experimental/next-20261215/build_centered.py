"""G50 candidate B: replace normalization only. A and B never select each other."""
from measure_rows import *
def main():
    spec=json.loads((D/'receipt.json').read_text())
    assert spec['sha256']==sha(D/'g50.so')=='0e182e3d4b0c173adee8e4b77138101bfd8fe997513ed91ec044536de001aa29'
    assert sha(D/'resident.c')=='95fdc914ab026db688c00510eae34a28b10bdd11bbdac303627cc6c682ad6c70'
    checks=json.loads((OUT/'row-test.json').read_text())
    assert checks['hash']==sha(HERE/'centered.h') and all('13 rasters' in checks[z] for z in ('thread','address,undefined'))
    assert spec['conf']==sha(D/'view.conf') and spec['output']==[3888,2912,50] and spec['monitor']==25
    cc,ld=spec['commands'][-2:]
    code=one((D/'resident.c').read_text(),'#include "fused_nr.h"','#include "fused_nr.h"\n#include "centered.h"')
    code=one(code,'else x2v_fused_rows(&fused_pre_ops,','else mid_rows(&fused_pre_ops,')
    out=OUT/'rows'
    out.mkdir(exist_ok=True)
    (out/'resident.c').write_text(code)
    for cmd in (cc,ld):assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    assert ld.count(cc[-1])==1
    ix=cc.index('-I')
    cc[ix:ix]=['-I',str(D),'-I',str(HERE)]
    ld[ld.index(cc[-1])]=str(out/'resident.o')
    cc[cc.index('-c')+1]=str(out/'resident.c')
    cc[-1]=str(out/'resident.o')
    ld[-1]=str(out/'mid50.so')
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    for cmd in (cc,ld):subprocess.run(cmd,cwd=ROOT,check=True)
    assert elf_abi(out/'mid50.so')==elf_abi(D/'g50.so')
    report=dict(parent=spec['sha256'],sha256=sha(out/'mid50.so'),geometry=spec['output'],
                monitor=spec['monitor'],header=checks['hash'],installed=False,noise_path='untouched')
    print(report)
    (OUT/'rows.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
