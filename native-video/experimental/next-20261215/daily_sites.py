"""Independent offline image-only comparisons against the exact Z6 build inputs.
Never edit the boot/controller, rates or headers in the predecessor."""
import sys,os,json,shutil,hashlib
from pathlib import Path
from shadow_source import configure_shadow
HERE=Path(__file__).resolve().parent
PAL=HERE.parent/'recording-incident-20261215'
sys.path.insert(0,str(PAL/'w'))
import make_receiver as w
from compile_traces import one,sha,ROOT,parent,B,compile_one
OUT=ROOT/'local-verification/next-20261215/daily'
BASE=ROOT/'local-verification/recording-incident-20261215/w'
def sliced(src):
    assert src.count('x2v_dpc_plan(')==2 and src.count('x2v_dpc_repair(')==1
    src=one(src,'#include "oem_spotmap.h"','#include "raster_plan.h"')
    src=one(src,'last-first<=4','last-first<=8')
    src=one(src,'first+=2;last-=2;','first+=4;last-=4;')
    return src.replace('4-row seam','8-row seam').replace('x2v_dpc_plan(','source_plan(').replace('x2v_dpc_repair(','source_repair(')
def file_json(f):return json.loads(f.read_text())

def build_one(rate,weak,soft=False):
    assert not soft or weak
    label='progressive' if soft else 'plus-shadow' if weak else 'source'
    folder=OUT/label/str(rate)
    folder.mkdir(parents=True,exist_ok=True)
    origin=parent(rate)
    filters=B/'integrated'/str(rate)
    baseline=file_json(BASE/'receivers.json')
    old=baseline['rates'][str(rate)]
    r=file_json(ROOT/'releases/x2v-20261215z6-boot/manifest.json')
    assert r['runtime'][f'/system/lib64/libx2v_quality{rate}_20261215w.so']==old['product']
    assert sha(BASE/f'quality{rate}.so')==old['product'] and sha(PAL/'t/owner.h')==baseline['owner']
    def patch(text):
        assert text==(origin/'resident.c').read_text()
        s=w.hook(text)
        assert hashlib.sha256(s.encode()).hexdigest()==old['source']
        shutil.copyfile(HERE/'shadow.h',folder/'shadow.h')
        if weak:
            f=(filters/'fused_nr.h').read_text()
            f=one(f,'    if(iso){','    shadow_frame_iso=x2v_frame_nr.iso?iso:0;\n    if(iso){')
            (folder/'fused_nr.h').write_text(f)
            s=one(s,'#include "fused_nr.h"','static unsigned shadow_frame_iso;\n#include "fused_nr.h"')
        if rate==30:
            s=configure_shadow(s,folder,filters,one,weak)
            if weak:
                header=folder/'input_dpc.h'
                h=one(header.read_text(),',x2v_frame_nr.iso))continue;',',shadow_frame_iso))continue;')
                header.write_text(h)
        else:
            shutil.copyfile(HERE/'raster_plan.h',folder/'raster_plan.h')
            (folder/'slice.h').write_text(sliced((origin/'slice.h').read_text()))
            s=one(s,'#include "slice.h"',f'#define X2V_TRIAL_SHADOW {int(weak)}\n#include "slice.h"')
            s=one(s,'x2v_dpc_repair(raster,','source_repair(raster,')
            if weak:
                s=one(s,'#include "body_map.h"','#include "body_map.h"\n#include "shadow.h"')
                s=one(s,'x2v_local_load(dpc_sites,','shadow_load(dpc_sites,')
        if soft:
            from shadow_source import progressive
            progressive(folder,rate,one)
        return s
    info=compile_one(folder,rate,patch,PAL/'t',('unsetenv','ferror','fgetc'))
    info.update(parent_z6=old['product'],installed=False,rate=rate,lower_shadow_only=weak,progressive=soft)
    (folder/'evidence.json').write_text(json.dumps(info,indent=2)+'\n')
    print(rate,label,info['product'][:12],flush=True)
    return info
if __name__=='__main__':
    for key in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[key]=str(ROOT/'local-verification/dr-curve-20261214'/key.lower())
    if "--progressive" in sys.argv:
        extra=[build_one(r,True,True) for r in (24,25,30)]
        (OUT/"progressive.json").write_text(json.dumps(extra,indent=2)+"\n")
        sys.exit(0)
    studies=[build_one(rate,weak)for rate in (24,25,30)for weak in (False,True)]
    assert len({r["product"] for r in studies})==6
    (OUT/'build.json').write_text(json.dumps(studies,indent=2)+'\n')
