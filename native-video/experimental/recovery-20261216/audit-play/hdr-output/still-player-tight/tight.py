"""Independent C2 one-pair variant. No changes to B5 or the original candidate."""
import importlib.util, json, os, shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_b5_still_parent',HERE.parent/'still_player.py')
parent=importlib.util.module_from_spec(spec)
spec.loader.exec_module(parent)
WORK=parent.OUT/'still-player-tight'
STAGE=WORK/'src'
ROOT=parent.ROOT
WORK.mkdir(exist_ok=True,parents=True)
parent.WORK=WORK
parent.STAGE=STAGE
parent.OUT=WORK
base_stage=parent.stage
one=parent.one
digest=parent.digest

def accept_tight(s):
    return one(s,'v.sdr!=="sdr-"+serial+".ppm"',
        '(v.sdr!=="sdr-"+serial+".ppm" && !(v.sdr==="" && v.sdrVia==="B5"))')

def surface(s):
    return accept_tight(parent.surface(s))

def stage():
    b5=base_stage()
    main=STAGE/'prr_play.c'
    s=main.read_text()
    a=s.index('/* No persistent threads.')
    b=s.index('static double now_ms(void)',a)
    s=s[:a]+(HERE/'worker_tight.inc').read_text()+'\n'+s[b:]
    assert s.count('if(still.path)still_retire();')==2
    s=s.replace('if(still.path)still_retire();','if(still.path)still_retire(1);')
    s=one(s,'if(still.path&&!play)still_retire();','if(still.path&&!play)still_retire(0);')
    main.write_text(s)
    for k in ('hdr_frame.h','hdr_frame.c'):
        p=STAGE/k
        s=one(p.read_text(),'const uint8_t *original,unsigned repairs,','unsigned repairs,')
        if k=='hdr_frame.h':s=one(s,'sdr[HDR_N*3], base[HDR_N*3]','base[HDR_N*3]')
        else:s=one(s,'    memcpy(out->sdr,original,sizeof out->sdr);\n','')
        assert '->sdr' not in s
        p.write_text(s)
    shutil.copyfile(HERE/'publish_tight.c',STAGE/'publish.c')
    return b5
parent.stage=stage

if __name__=='__main__':
    parent.build()
    receipt=WORK/'receipt.json'
    doc=json.loads(receipt.read_text())
    doc.update(sdr_copy=False,static_pairs=1,reserve_bytes=8<<20,
               transforms={p.name:digest(p)for p in (HERE/'tight.py',HERE/'worker_tight.inc',HERE/'publish_tight.c')})
    receipt.write_text(json.dumps(doc,indent=2)+'\n')
