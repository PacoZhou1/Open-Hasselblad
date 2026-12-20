"""Equivalence/host timings only, without a connection to a camera."""
import os,sys,json,tempfile,subprocess
from pathlib import Path
import numpy as np
from prepare_pair import SRC,OUT,HERE,ROOT
from trios import D,FUS,src,oem,one,sha,elf_abi

def check_source(tmp):
    code=(SRC/'test_trios.c').read_text()
    code=one(code,'#include "trios.h"', '#include "centered.h"\nenum {GT_W=3888,GT_STRIDE=3968};')
    code=code.replace('gt_rows(', 'mid_rows(').replace('gt_compatible(', 'mid_compatible(')
    code=one(code,'4000.72f,', '4000.72f,800.1f,8192.0f,8192.25f,')
    code=one(code,'10 rasters,','13 rasters,')
    code=one(code,'int i=-6;i<60;', 'int i=-12;i<132;')
    (tmp/'check.c').write_text(code)
    for f in (src/'prr_pre.c',FUS/'observed_class.c',FUS/'observed_all.c'):
        (tmp/f.name).write_text(one(f.read_text(),'s[x - two]','*(s + x - two)'))
def check(tmp,mode):
    cmd=['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','-DX2V_FUSED_50_NR=1',
         '-I',HERE,'-I',D,'-I',src,'-I',FUS,'-I',oem,'-I',SRC]
    if mode:cmd+=['-fsanitize='+mode,'-fno-sanitize-recover=all']
    dest=tmp/'bench'
    subprocess.run([*cmd,oem/'oem_spotmap.c',tmp/'check.c',tmp/'prr_pre.c',
         FUS/'fused_pre.c',tmp/'observed_all.c',tmp/'observed_class.c',FUS/'reduce.c','-o',dest],check=True)
    return subprocess.check_output([dest]+([] if mode else ['time']),text=True,timeout=60).strip()
def summarize(text):
    a=np.array([line.split()for line in text.splitlines()],dtype=float)
    out={}
    for hist in (0,1):
        floats=a[a[:,0]==hist,1:]/1e6
        ratios=floats[:,1]/floats[:,0]
        out['histogram' if hist else 'image']=dict(pairs=len(floats),median_ms=np.median(floats,axis=0).tolist(),
            paired_ratio_q25_q50_q75=np.percentile(ratios,[25,50,75]).round(4).tolist(),
            faster=int((ratios<1).sum()))
    return out
def main():
    with tempfile.TemporaryDirectory()as d:
        where=Path(d)
        check_source(where)
        report={'offline':True,'hash':sha(HERE/'centered.h')}
        for mode in ('address,undefined','thread'):
            report[mode]=check(where,mode)
            print(mode,report[mode],flush=True)
        report.update(summarize(check(where,'')))
        print(report)
        OUT.mkdir(exist_ok=True,parents=True)
        (OUT/'row-test.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
