"""Offline candidate validation; receipt files on a body are written only by its owner.
Read original ID files and MOV tails again instead of trusting an old aggregate."""
from pathlib import Path
import json, sys, hashlib
from verify_release import read_version, HERE,E
sys.path.insert(0,str(HERE.parent/'field-20261215'))
from record_check import audit_take,source_counts
from continuity import audit, movie
def take(p):return json.loads(p.read_text())
def gate(v):
    folder=E/v
    captures=E/'device'/v
    meta,files=read_version(v)
    assert meta['requires']==meta['fallback']=='20261215z6'
    assert meta['extra']['split_header'] and not meta['extra']['queue_trace']
    assert b'export X2V_COLD_WINDOW=$$' in files[meta['boot']]
    assert 'fail diagnostic_only' not in (folder/'release/activate.sh').read_text()
    assert take(folder/'offline-check.json')['package']==meta['sha256']
    assert (folder/'staged').read_text()==take(folder/'release/delivery.json')['sha256']
    before,video,after=[take(folder/('ratio1-'+x+'.json')) for x in ('before','video','return')]
    assert len({t['state']['supervisor_pid'] for t in [before,video,after]})==1
    for t in [before,after]:
        assert t['state']['mode']=='photo' and t['state']['photo_ready'] and not t['gui']['transition']
        assert t['gui']['sixReady'] and 'E_CropMode_Ratio65to24(1)' in t['camera'] and 'Single(0)' in t['camera']
    assert video['state']['backend_ready'] and not video['gui']['transition'] and video['gui']['mode']=='video'
    assert 'Override(3)' in video['camera'] and 'E_CropMode_None(0)' in video['camera'] and not video['gui']['sixReady']
    w=source_counts(captures/'wide')
    assert w['all_ids'] and w['span']==w['written']==w['received'] and w['span']>=60
    rates={}
    for rate in (24,25,30):
        root=captures/str(rate)
        a=audit_take(root)
        assert a['status']=='CONTINUOUS' and a['all_ids'] and a['rate']==rate
        # audit_take returns frame counters; the separate continuity audit
        # binds the session, focus snapshots, histogram and MOV footer.
        a.update(audit(root))
        assert a==take(root/'verification.json')
        assert a['afc_human_bookends'] and a['written']>=60
        assert all(a[k]==0 for k in ('lost_after_receive','missing_before_receive','interior_missing'))
        assert 'Single(0)' in (root/'restore').read_text()
        rates[str(rate)]={**a,'stem':Path((root/'clip').read_text().strip()).stem}
    special={}
    if meta['extra'].get('source_slots_50'):
        from audit50 import check
        assert meta['extra']['source_slots_50']==8
        assert not any(meta['extra'].get(k) for k in ('play_probe','capture_probe','motion_probe','panel_diagnostic'))
        assert not any(k.endswith(('C2Surface.qml','C2HdrWindow.qml','PanelProbe.qml','MotionPair.qml')) for k in files)
        assert b'--hdr-dir' not in files[meta['player']] and b'--hdr-motion' not in files[meta['player']]
        assert 'no_pass_50' in (folder/'release/activate.sh').read_text()
        root=captures/'50-release'
        hi=check(root)
        assert hi['continuous'] and hi['native_ids']==hi['written']>=5000
        assert hi['repaired']>0 and hi['filtered']==0
        verified=take(root/'verify-bytes.json')
        assert verified['indices']==[0,1,hi['written']//2,hi['written']-1] and len(set(verified['decoded']))==4
        movie((root/'tail').read_bytes(),int((root/'size').read_text()),hi['written'],50,take(root/'meta.json')['bytes'])
        real=take(E/'device'/('50-release-'+v+'-take.json' if v!='20261216d1' else '50-release-take.json'))
        assert 'RunningCont(3)' in real['active'] and 'Human(1)' in real['active']
        assert real['motion']['ibis_requested'] and real['motion']['native_ready'] and not real['motion']['imu_overflow']
        assert real['before']['supervisor_pid']==before['state']['supervisor_pid']
        special=dict(fifty=hi,decoded=verified['indices'],hdr_playback=False)
    return dict(version=v,sha=meta['sha256'],fallback=meta['fallback'],boot=meta['boot'],**special,
                boot_sha=meta['files'][meta['boot']],supervisor=before['state']['supervisor_pid'],
                drive='GUI video and photo commands with 65:24; no injected button edges',
                wide=w, daily=rates)
if __name__=='__main__':
    obj=gate(sys.argv[1])
    (E/sys.argv[1]/'host-gate.json').write_text(json.dumps(obj,indent=2)+'\n')
    print(obj['version'],obj['wide']['span'],[(k,v['written'])for k,v in obj['daily'].items()])
