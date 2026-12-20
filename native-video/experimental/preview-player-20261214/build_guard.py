"""Pair the optional CFA-aware shoulder with exactly the existing pool player.
This builds an offline A/B, not a boot selector, phone or camera install.
"""
from make_player import ROOT,HERE,OUT,SRC,app,c,sha,os,sys,shutil,json
from pathlib import Path
import tempfile
sys.path.insert(0,str(HERE.parent/'dr-curve-20261214'/'offline-display'))
import evidence_guard

DEST=OUT.parent/'pool-guard'
def compile_guard():
    assert not (DEST/'staged').exists()
    old=json.loads((OUT/'receipt.json').read_text())
    assert old['host_build_only'] and sha(OUT/'x2v_prr_play')==old['sha256']
    assert all(sha(SRC/name)==h for name,h in old['sources'].items())
    dst=DEST/'src'
    shutil.copytree(SRC,dst,dirs_exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        header=evidence_guard.derive(SRC,Path(d))
        shutil.copyfile(Path(d)/'display_shoulder.h',dst/'display_shoulder.h')
    ref=c.OUT/'offline-display/room/evidence-guard-src/display_shoulder.h'
    assert sha(ref)==sha(dst/ref.name)==header['output_header_sha256']
    diff={f.name for f in dst.iterdir() if f.is_file() and sha(f)!=sha(SRC/f.name)}
    assert diff=={'display_shoulder.h'}
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):os.environ[k]=str(c.OUT/k.lower())
    app.P,app.B=dst,DEST
    app.built.clear()
    flags=json.loads((c.OUT/'player/receipt.json').read_text())['flags']
    fresh=app.build('x2v_prr_play',[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c'],[],flags)
    for k in ['needed','imports','exports','sources']:
        assert fresh[k]==old[k],k
    assert fresh['sha256']!=old['sha256']
    fresh.update(display_guard=header,host_build_only=True,installed=False,parent_sha256=old['sha256'],
        pair=True,cached=False)
    (DEST/'receipt.json').write_text(json.dumps(fresh,indent=2)+'\n')
    print('Player A/B:',old['sha256'][:12],fresh['sha256'][:12],diff)
if __name__=='__main__':compile_guard()
