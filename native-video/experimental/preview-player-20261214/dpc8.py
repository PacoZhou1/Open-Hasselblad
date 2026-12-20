"""Verify an isolated playback variant; no real decoder calls."""
from pathlib import Path
import json,tempfile,subprocess,shutil
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SRC=ROOT/'local-verification/remaining-20261214/play/stream2/src'
def adapt(src):
    path=src/'display_dpc.h'
    s=path.read_text()
    k='static inline unsigned repair_display('
    assert s.count(k)==1
    s=s.replace(k,(HERE/'dpc8.inc').read_text()+'\n'+k)
    a='    if (!m->count || v->scale!=4'
    assert s.count(a)==1
    path.write_text(s.replace(a,'    if (v->scale==8) return repair_preview8(v,d,rgb,m);\n'+a))
def run():
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        src=d/'src'
        shutil.copytree(SRC,src)
        adapt(src)
        cmd=['cc','-std=c11','-O2','-DX2V_GALLERY_METADATA','-Wall','-Werror',
            '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',src,
            src/'oem_spotmap.c',src/'prr_view.c',HERE/'test_dpc8.c','-o',d/'test','-lm']
        subprocess.run(cmd,check=True)
        n,k=map(int,subprocess.check_output([d/'test'],text=True).split())
        info=dict(scope="Host generated Bayer; compare sparse redraw with repair then full render. No device speed claim.",
          scale=8,width=486,height=364,orders=4,strides=[3888,3968],
          patched=n,changed_rgb_components=k,compared_components=8*486*364*3,
          mismatch=0,input_changed=False,invalid_sync_and_length_rejected=True)
        print(info)
        (HERE/'dpc8-results.json').write_text(json.dumps(info,indent=2)+'\n')
if __name__=='__main__':run()
