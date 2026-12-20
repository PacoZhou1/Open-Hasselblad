"""Evaluate a collected three-rate release run, using the package and readbacks.
No transport in this file. Status file is a result, never a way to skip a test.
"""
import json,re,sys,hashlib
from pathlib import Path
from accept import report
def validate(release,evidence):
    expected=json.loads((release/'manifest.json').read_text())
    assert hashlib.sha256((release/expected['package']).read_bytes()).hexdigest()==expected['sha256']
    assert (evidence/'qa-done').read_text().strip()=='PASS'
    assert (evidence/'runtime-test').read_text().strip()=='READY'
    assert (evidence/'sha.qa').read_bytes()==(release/'runtime.sha').read_bytes()
    out={}
    for fps in (30,25,24):
        prefix='rate'+str(fps)+'-'
        target=evidence/str(fps)
        target.mkdir(exist_ok=True)
        for fname,k in [('video.json','meta.json'),('quality','quality.txt'),('dpc','dpc.txt'),('clip','clip'),('evidence.jsonl','frames.jsonl')]:
            p=evidence/(prefix+fname)
            if k=='frames.jsonl' and not p.exists() and fps!=30:continue
            (target/k).write_bytes(p.read_bytes())
        for f in ('tail','size'):assert (target/f).is_file(),f
        def read(n):return json.loads((evidence/(prefix+n+'.json')).read_text())
        entry=read('entry')
        assert entry['profile_id']==f'raw_3920_2946_{fps}' and entry['backend_ready'] and not entry['usb_hold']
        assert entry['session']=='up' and entry['mode']=='video' and entry['source_pid']>1
        idle=read('idle')
        saved=read('saved')
        assert saved['preview_seen']>idle['preview_seen']>0
        assert (evidence/(prefix+'exp')).read_text().find('sv_selected = 108')!=-1
        spec={'fps':fps,'probe':False,'sv':108}
        (target/'receipt.json').write_text(json.dumps(spec))
        data=report(target)
        assert data['ok'] and data['counts']['repaired']>0 and data['counts']['deps']>0
        assert data['mov']['fps']==fps and data['mov']['frames']==data['counts']['active']
        out[fps]=data
    final=json.loads((evidence/'final-photo.json').read_text())
    assert final['photo_ready'] and final['mode']=='photo' and final['session']=='down'
    assert final['profile_id']=='raw_3920_2946_30'
    assert 'AperturePriority(1)' in (evidence/'after.exp').read_text()
    m={'rates':out,'verified_files':expected['sha256'],'reboot_checked':False}
    (evidence/'acceptance.json').write_text(json.dumps(m,indent=2))
    return m
if __name__=='__main__':
    m=validate(Path(sys.argv[1]),Path(sys.argv[2]))
    for k,v in m['rates'].items():
        print(k,v['source'],v['counts'])
