"""Offline acceptance only. Never contact a camera or emit device pass markers."""
from pathlib import Path
import sys, hashlib, json, tarfile, re, subprocess
HERE=Path(__file__).resolve().parent
E=HERE.parents[2]/'local-verification/recovery-20261216'
sys.path.insert(0,str(HERE/'audit-af'))
import audit_a9 as audit

def sha(data):return hashlib.sha256(data).hexdigest()
def read_version(v):
    d=E/v/'release'
    info=json.loads((d/'manifest.json').read_text())
    assert info['version']==v and info['firmware'] and not info['private_map_included']
    assert sha((d/info['package']).read_bytes())==info['sha256']
    assert sha((d/'transfer.tar').read_bytes())==json.loads((d/'delivery.json').read_text())['sha256']
    with tarfile.open(d/info['package']) as t:
        entries=t.getmembers()
        assert all((x.isfile() or x.isdir()) and not x.name.startswith('/') and '..' not in Path(x.name).parts for x in entries)
        assert len(set(x.name for x in entries))==len(entries)
        files={x.name[7:]:t.extractfile(x).read() for x in entries if x.isfile()}
    assert {k:sha(x)for k,x in files.items()}==info['files']
    for k,x in files.items():
        if k.endswith('.sh'): subprocess.run([audit.MKSH,'-n'],input=x,check=True)
    binding=files[info['stub']]
    for k,h in info['runtime'].items():
        if k in files:assert sha(files[k])==h
        assert (h+'  '+k).encode() in binding
    return info,files

def verify(v):
    info,files=read_version(v)
    old,prior=read_version('20261216a9')
    assert old['sha256']==audit.PIN
    parts={Path(k).name:a for k,a in files.items()}
    ack=next(x for x in parts if x.startswith('x2v_vot_preference_daemon_'))
    assert parts[ack]==audit.daemon(audit.release()[ack].decode()).encode()
    assert sha(parts[ack])+'  $PREF_DAEMON' in files[info['session']].decode()
    tests=audit.ack_trials(parts[ack].decode())
    assert tests==audit.receipt_result(audit.release())['candidate']
    route=audit.profiles(parts)
    checks=audit.js_checks(parts,route)
    log_only=info['extra'].get('queue_trace',False)
    panel=info['extra'].get('panel_diagnostic',False)
    display=info['extra'].get('play_probe',False)
    diagnostic=panel or log_only or display or v in ('20261216b1','20261216b4')
    assert display == ('C2HdrWindow.qml' in parts) == (b'hdr_video_test' in parts['main.qml'])
    assert display == (b'--hdr-dir' in files[info['player']]) == (b'--hdr-dir' in files[info['supervisor']])
    assert (b'fail diagnostic_only' in (E/v/'release/activate.sh').read_bytes()) == diagnostic
    assert panel == ('PanelProbe.qml' in parts) == ('PanelFrame.qml' in parts)
    assert (b'x2vHdrAction' in parts['main.qml'])==panel
    same=[24,25,30] if log_only or info['extra'].get('split_header') else [24,25,30,50]
    if info['extra'].get('split_header') and not log_only:
        q=files['/system/lib64/libx2v_quality50_'+v+'.so']
        if info['extra'].get('capture_probe'):
            assert diagnostic and q==(E/'audit-af/queue/gap/diagnostic.so').read_bytes()
        elif info['extra'].get('slot_wait_ms_50')==32:
            assert q==(E/'receivers/50-wait32/g50.so').read_bytes()
            assert info['extra']['source_slots_50']==8
        else:assert q==(E/'receivers/50-aligned/g50.so').read_bytes()
        assert b'g50q.bin' not in q and b'runPrrTrial' not in parts['main.qml']
    if log_only:
        assert 'fail diagnostic_only' in (E/v/'release/activate.sh').read_text()
        probe=E/'audit-af/queue'
        if info['extra'].get('split_header'):probe=probe/'prefix'
        assert files['/system/lib64/libx2v_quality50_'+v+'.so']==(probe/'g50.so').read_bytes()
    for fps in same:
        path='/system/lib64/libx2v_quality%d_%s.so'%(fps,v)
        assert files[path]==prior[path.replace(v,old['version'])]
    assert b'--compact-motion' in files[info['player']]
    assert b'--compact-motion' in files[info['supervisor']]
    assert b'1\n'==next(x for k,x in files.items()if k.endswith('/allow-auto6'))
    result=dict(version=v,package=info['sha256'],count=len(files),scope='host only',new_approvals=False,
                acknowledgement=tests,profiles=route,ui=checks,unchanged_receivers=same,diagnostic_only=diagnostic)
    (E/v/'offline-check.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS',v,len(files),tests['lost_once'])
if __name__=='__main__':verify(sys.argv[1])
