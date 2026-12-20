"""Independent scalar and multi-threaded comparison for G50. No camera access."""
from pathlib import Path
import sys, tempfile, hashlib,json,subprocess
from switch import HERE,one
N=HERE.parent/'next-20261215'
E=HERE.parents[2]/'local-verification/recovery-20261216'
sys.path.insert(0,str(N))
import measure_rows as mr
def body():
    base=(N/'centered.h').read_text()
    body=base[base.index('static void mid_rows'):base.index('#endif')]
    a=body.index('    if(!mid_safe(')
    b=body.index('    for(int r=first;r<last;r++)')
    body=body[:a]+'''    struct delta50 delta;
    if(!make_delta50(&delta,(uint32_t)g,bias)){
        mid_rows(ops,p,src,dst,black,first,last,packet);return;
    }
'''+body[b:]
    body=body.replace('mid_line(s,d,','delta50_line(s,d,').replace('gain,seed);','&delta);')
    return '#include "centered.h"\n'+(HERE/'residual.h').read_text()+body.replace('static void mid_rows(', 'static void delta_rows(')
def run():
    with tempfile.TemporaryDirectory()as td:
        tmp=Path(td);mr.check_source(tmp)
        (tmp/'delta_rows.h').write_text(body())
        f=tmp/'check.c'
        src=one(f.read_text(),'#include "centered.h"','#include "delta_rows.h"')
        src=one(src.replace('mid_rows(', 'delta_rows('),'if(!which)x2v_fused_rows(', 'if(!which)mid_rows(')
        f.write_text(src)
        r={'sha':hashlib.sha256(body().encode()).hexdigest(),'camera_verified':False}
        for kind,fl in [('rdm',[]),('base',['-DX2V_DELTA_NO_RDM'])]:
            app=tmp/'math'
            subprocess.run(['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','-fsanitize=undefined','-fno-sanitize-recover=undefined',*fl,HERE/'check_delta.c','-o',app],check=True)
            r[kind]=subprocess.check_output([app],text=True).strip()
        for mode in ('address,undefined','thread',''):
            x=mr.check(tmp,mode)
            if not mode:x=mr.summarize(x)
            r[mode or 'pairs']=x;print(x,flush=True)
        (E/'delta.json').write_text(json.dumps(r,indent=2)+'\n')
if __name__=='__main__':run()
