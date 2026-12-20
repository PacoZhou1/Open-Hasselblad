"""A/B on the existing G50 normalization and row mask. No camera transport."""
from pathlib import Path
import sys, tempfile, hashlib,json
from switch import one,HERE
NEXT=HERE.parent/'next-20261215'
E=HERE.parents[2]/'local-verification/recovery-20261216'
sys.path.insert(0,str(NEXT))
import measure_rows as mr
def body():
    base=(NEXT/'centered.h').read_text()
    fn=base[base.index('static void mid_rows'):base.index('#endif')]
    fn=fn.replace('mid_rows(', 'burst_rows(').replace('mid_line(s,d,','burst_line(s,d,')
    return (HERE/'burst.h').read_text()+fn
def run():
    with tempfile.TemporaryDirectory()as td:
        tmp=Path(td);mr.check_source(tmp)
        (tmp/'burst_rows.h').write_text(body())
        f=tmp/'check.c'
        src=one(f.read_text(),'#include "centered.h"','#include "burst_rows.h"')
        src=one(src.replace('mid_rows(', 'burst_rows('),'if(!which)x2v_fused_rows(', 'if(!which)mid_rows(')
        f.write_text(src)
        r={'sha':hashlib.sha256(body().encode()).hexdigest(),'real_time_on_camera':False}
        for mode in ('address,undefined','thread',''):
            x=mr.check(tmp,mode)
            if not mode:x=mr.summarize(x)
            r[mode or 'pairs']=x; print(x,flush=True)
        (E/'burst.json').write_text(json.dumps(r,indent=2)+'\n')
if __name__=='__main__':run()
