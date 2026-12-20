"""W: same T owner guard. Avoid scanning the entire first RAW for unused AWB."""
from pathlib import Path
import sys,os,json,shutil,tempfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'t'))
import receivers as t
from receivers import ROOT,sha,compile_one,one
OUT=t.OUT.parent/'w'
def wb(s):
    a=s.index('    int e = packed ? awb_estimate12',s.index('static void clip_wb('))
    b=s.index('    fprintf(stderr,"X2V_PRR_METADATA',a)
    old=s[a:b]
    assert old.count('x2v_capture_camera_meta(&clip_camera)')==1
    branch=old[old.index('    if (!native_rc) {'):]
    return s[:a]+'''    /* For PRR, capture the native settings at the start of the first
     * frame, falling back to its measured gains only if unavailable.
     * Preserve the original order for packed DNG. Never carry metadata
     * across clips. The borrowed buffer is used only on this callback. */
    int native_rc=packed ? -1 : x2v_capture_camera_meta(&clip_camera);
    int e=0;
    if (native_rc) {
        e=packed ? awb_estimate12(&pre,src,black,&as_shot[0],&as_shot[1])
                 : awb_estimate(&pre,src,black,&as_shot[0],&as_shot[1]);
        if(e) { as_shot[0]=default_meta.wb_red; as_shot[1]=default_meta.wb_blue; }
        if(packed) native_rc=x2v_capture_camera_meta(&clip_camera);
    }
    clip_meta=default_meta;
    clip_meta.wb_red=as_shot[0];clip_meta.wb_blue=as_shot[1];
    clip_meta.cct=0;
'''+branch+s[b:]
def hook(s):return wb(t.owner_patch(s))
def build():
    assert not (OUT/'staged').exists()
    OUT.mkdir(exist_ok=True,parents=True)
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    with tempfile.TemporaryDirectory() as tmp:
        results={}
        for rate in (30,24,25):
            result=compile_one(Path(tmp),rate,hook,t.HERE,('unsetenv',))
            assert result['imports']==['unsetenv']
            print(rate,result['product'][:12],flush=True)
            so=Path(tmp)/f'quality{rate}.so'
            shutil.copyfile(so,OUT/so.name)
            results[rate]=result
    (OUT/'receivers.json').write_text(json.dumps(dict(owner=sha(t.HERE/'owner.h'),rates=results),indent=2)+'\n')
if __name__=='__main__':build()
