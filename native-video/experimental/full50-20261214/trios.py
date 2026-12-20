"""Offline G50 exact low-ISO grouping. Rebuild in a throwaway directory."""
from build import ROOT,HERE,SNAP,FUS,one,elf_abi,sha
from pathlib import Path
import subprocess,json,os,tempfile
import numpy as np
B=ROOT/'local-verification/remaining-20261214'
D=B/'g50triplet'
src=SNAP/'prores-raw-encoder'
oem=HERE.parent/'standby-usb-noise-20261209/oem'
def runhost(tmp,flavor):
    flags=['clang','-std=c11','-Wall','-Wextra','-Werror','-O3','-DX2V_FUSED_50_NR=1',
        '-I',D,'-I',src,'-I',FUS,'-I',oem,'-I',HERE]
    if flavor:flags+=['-fsanitize='+flavor,'-fno-sanitize-recover=all']
    dest=tmp/'check'
    # s[x - two] underflows in the old scalar code (two is size_t).
    # Keep frozen archives unchanged. Correct the reference address only;
    # neither the NEON arithmetic nor the reference image math changes.
    for file in (src/'prr_pre.c', FUS/'observed_all.c', FUS/'observed_class.c'):
        scalar=one(file.read_text(),'s[x - two]','*(s + x - two)')
        (tmp/file.name).write_text(scalar)
    subprocess.run([*flags,oem/'oem_spotmap.c',HERE/'test_trios.c',tmp/'prr_pre.c',
                  FUS/'fused_pre.c',tmp/'observed_class.c',tmp/'observed_all.c',FUS/'reduce.c',
                  '-o',dest],check=True,cwd=tmp)
    return subprocess.check_output([dest]+([] if flavor else ['time']),text=True,cwd=tmp).strip()
def device_check(tmp):
    recipe=json.loads((D/'receipt.json').read_text())
    assert recipe['sha256']==sha(D/'g50.so')=='0e182e3d4b0c173adee8e4b77138101bfd8fe997513ed91ec044536de001aa29'
    assert sha(D/'resident.c')=='95fdc914ab026db688c00510eae34a28b10bdd11bbdac303627cc6c682ad6c70'
    assert recipe['conf']==sha(D/'view.conf')
    code=one((D/'resident.c').read_text(),'#include "fused_nr.h"',
             '#include "fused_nr.h"\n#include "trios.h"')
    code=one(code,'else x2v_fused_rows(&fused_pre_ops,','else gt_rows(&fused_pre_ops,')
    (tmp/'resident.c').write_text(code)
    cc,ld=recipe['commands'][-2:]
    for cmd in (cc,ld):assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    assert Path(cc[-3])==D/'resident.c'
    ld[ld.index(cc[-1])]=str(tmp/'resident.o')
    cc[-3]=str(tmp/'resident.c');cc[-1]=str(tmp/'resident.o')
    ld[-1]=str(tmp/'g50.so')
    ix=cc.index('-I')
    cc[ix:ix]=['-I',str(D),'-I',str(HERE)]
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    for cmd in (cc,ld):subprocess.run(cmd,cwd=ROOT,check=True)
    assert elf_abi(tmp/'g50.so')==elf_abi(D/'g50.so')
    return dict(replaces_only='fallback rows when NR inactive',parent=recipe['sha256'],
          output=sha(tmp/'g50.so'),source=sha(tmp/'resident.c'),header=sha(HERE/'trios.h'),
          conf=recipe['conf'],abi_match=True,installed=False)
def bench(tmp):
    samples=np.array([line.split() for line in runhost(tmp,'').splitlines()],dtype=float)
    data={}
    for hist in (0,1):
        vals=samples[samples[:,0]==hist,1:]/1e6
        ratio=vals[:,1]/vals[:,0]
        data['with_hist' if hist else 'image_only']=dict(pairs=len(vals),
            median_ms=np.median(vals,axis=0).round(5).tolist(),
            paired_p25_p50_p75=np.percentile(ratio,[25,50,75]).round(5).tolist(),
            faster=int((ratio<1).sum()))
    return data
def main():
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)
        evidence={'platform':'host arm64; exact four-worker results; speeds for row work only in one host thread, not device FPS'}
        for mode in ('address,undefined','thread'):
            proof=runhost(tmp,mode)
            assert '10 rasters, 4 workers:' in proof
            evidence[mode]=proof
        evidence['test']=sha(HERE/'test_trios.c')
        evidence['build']=device_check(tmp)
        evidence['benchmark']=bench(tmp)
        print(evidence['benchmark'])
    (HERE/'trios-results.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
