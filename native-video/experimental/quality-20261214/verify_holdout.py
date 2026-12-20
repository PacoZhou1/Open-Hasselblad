"""Validate the compiled DPC and dependent repair on decoded source files.
Report counts only. No camera, firmware writes, or export of a per-body map.
"""
from collections import Counter
import ctypes as c
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from crossrate import D, dh, compact

THRESHOLDS = (1024, 2048, 4096)


def build(tmp):
    src = Path(tmp)/"review.c"
    src.write_text("""#include "dependent_rows.h"
int fix(uint16_t *p, const uint32_t *sites, size_t count, int fps) {
    struct x2v_dpc_patch plan[256];
    size_t n = 0;
    if (count > 256) return -1;
    if (x2v_dpc_repair(p, X2V_DPC_W, X2V_DPC_W*X2V_DPC_H, sites, count, plan, &n)) return -1;
    return n + x2v_refresh_dependents(p, X2V_DPC_W, X2V_DPC_W*X2V_DPC_H, sites, count, plan, fps, 5);
}
""")
    lib=Path(tmp)/"review.so"
    subprocess.run(["cc","-o",lib,"-std=c11","-O2","-shared","-fPIC","-I",dh.OEM,
                    "-I",Path(dh.__file__).parent,src,dh.OEM/"oem_spotmap.c"],check=True)
    fix = c.CDLL(str(lib)).fix
    fix.argtypes = [c.c_void_p,c.c_void_p,c.c_size_t,c.c_int]
    fix.restype = c.c_int
    return fix


def votes(a, hist):
    # Independent of the sparse neighbourhood rescan. Count every valid R/B
    # site, including those neither mapped nor touched in this experiment.
    for phase, gap in dh.gap(a):
        y,x=np.where(gap>THRESHOLDS[0])
        idx=(y*2+phase+2)*dh.W+x*2+phase+2
        for threshold in THRESHOLDS:
            hist[threshold].update(idx[gap[y,x]>threshold].tolist())


def review(f, n, fps, entries, fix, dark):
    sites=np.array(sorted(entries),dtype=np.uint32)
    assert 0<len(entries)<=256
    before,after=({k:Counter() for k in THRESHOLDS} for _ in range(2))
    changed=Counter()
    frames=0
    for raw in dh.frames(f,n+2):
        edited=raw.copy()
        count=fix(edited.ctypes.data,sites.ctypes.data,len(entries),fps)
        assert count>=0
        diff=set(np.flatnonzero(raw!=edited).tolist())
        assert len(diff)==count
        for key in diff-entries:
            y,x=divmod(key,dh.W)
            assert 2<=y<dh.H-2 and y%6==5 and (fps==30 or x%2)
            assert (key-2*dh.W in diff&entries or key+2*dh.W in diff&entries)
            assert int(edited[y,x])==(int(edited[y-2,x])+int(edited[y+2,x])+1)//2
        changed.update(diff)
        if dark:
            votes(raw,before)
            votes(edited,after)
        frames+=1
    assert frames==n
    result=dict(frames=n,sites=len(changed),edits=sum(changed.values()),
                outside_source=len(set(changed)-entries))
    if dark:
        for t in THRESHOLDS:
            left,right=({k for k,v in bucket[t].items() if v>=8} for bucket in (before,after))
            result[str(t)]=dict(before=len(left),after=len(right),new=len(right-left))
    return result


def main():
    short=set(json.loads((dh.PRIV/'col-projected.json').read_text())[0])
    sites=set(json.loads((dh.PRIV/'mid.json').read_text()))-short
    assert all((k//dh.W)%2==k%2 for k in sites)
    data={"additional_sites":len(sites),"domain":"decoded only, first two discarded; 8/10","dark":{},"scene":{}}
    old=json.loads((D/'heldout-repair.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        fix=build(tmp)
        for tag in old['dark']:
            with compact(D/tag,12) as (f,n):
                assert n==12
                info=review(f,10,int(tag[-2:]),sites,fix,True)
                sparse=old['dark'][tag]['variants']['old_mid_deps']
                assert info['2048']['before']==old['dark'][tag]['stable']
                assert info['2048']['after']==sparse['remaining']
                data['dark'][tag]=info
                print(tag,info,flush=True)
        for f in [dh.BASE/'quality-20261212/real8.mov',*sorted(dh.PRIV.glob('*.mov'))]:
            data['scene'][f.stem]=review(f,6,30,sites,fix,False)
            assert data['scene'][f.stem]['edits']==old['scene'][f.stem]['variants']['old_mid_deps']['modified']
        print(data['scene'])
    (D/'verified-repair.json').write_text(json.dumps(data,indent=2)+'\n')


if __name__=='__main__':main()
