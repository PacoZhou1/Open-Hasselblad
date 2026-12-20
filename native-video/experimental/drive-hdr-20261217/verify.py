"""Offline acceptance of candidate archives. No camera or simulated release markers."""
from pathlib import Path
import hashlib,json,tarfile,subprocess,sys,tempfile
from drive_six import HERE

ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/drive-hdr-20261217'
BASE=ROOT/'releases/x2v-20261216d2-field'
MK=ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
BASE_ID='20261216d2'
def sha(b):return hashlib.sha256(b).hexdigest()
def read(f):return json.loads(f.read_text())
def hashes(b):
    lines=b.decode().splitlines()
    entries={v:k for k,v in (l.split('  ',1)for l in lines)}
    assert len(entries)==len(lines)
    return entries
def extract(f):
    with tarfile.open(f)as t:
        a={}
        for m in t:
            assert m.isfile() and not m.name.startswith('/') and '..' not in m.name and m.name not in a
            a[m.name]=t.extractfile(m).read()
        return a

def check(v,base,baseline):
    root=OUT/v
    p=root/'release'
    m=read(p/'manifest.json')
    t=read(p/'delivery.json')
    assert m['requires']==m['fallback']==BASE_ID and m['parent_sha']==base['sha256']
    assert m['firmware']==base['firmware'] and not m['private_map_included']
    assert t['version']==m['version']==v
    assert sha((p/m['package']).read_bytes())==t['package']==m['sha256']
    assert sha((p/'transfer.tar').read_bytes())==t['sha256']
    raw=extract(p/m['package'])
    tx=extract(p/'transfer.tar')
    assert len(tx)==t['members']
    tools=hashes(tx['tools.sha'])
    assert set(tx)==set(raw)|set(tools)|{'tools.sha'}
    assert raw=={k:tx[k] for k in raw}
    for k in tools:
        assert tx[k]==(p/k).read_bytes() and sha(tx[k])==tools[k]
    assert {k:sha(b)for k,b in raw.items()}==hashes(tx['payload.sha'])
    files={k[7:]:b for k,b in raw.items()}
    assert {k:sha(b)for k,b in files.items()}==m['files']
    assert hashes(tx['runtime.sha'])==m['runtime']
    external={k:h for k,h in m['runtime'].items() if k not in files}
    assert external=={k:h for k,h in base['runtime'].items() if k not in base['files']}
    for k,b in tx.items():
        if k.endswith('.sh'):subprocess.run([MK,'-n'],input=b,check=True)
    for k,h in m['runtime'].items():
        assert (h+'  '+k+'\n').encode()in files[m['stub']]
        if k in files:assert h==sha(files[k])
    assert files[m['boot']].count(base['boot'].encode())==2
    assert base['boot'].encode() in files[m['stub']]
    assert base['supervisor'].encode() in tx['qa_release.sh']
    assert b'test) player=x2v_prr_play_20261216d2;' in tx['qa_release.sh']
    assert base['boot'].encode()in tx['revert.sh']
    assert b'fail no_drive' in tx['activate.sh'] and b'fail no_pass_50' in tx['activate.sh']
    assert (b'fail diagnostic_only' in tx['activate.sh'])==m['extra']['diagnostic_only']
    assert m['extra']['slot_wait_ms_50']==32 and m['extra']['source_slots_50']==8
    flat={Path(k).name:b for k,b in files.items()}
    trial=m['extra']['diagnostic_only']
    assert m['extra']['drive_button']=='native-layout-passive-face'
    from drive_focus.passive import passive
    from drive_six import attach
    template=baseline['DriveAttach.qml'].decode()
    if m['extra']['six_drive']:
        template=attach(template)
    assert flat['DriveAttach.qml']==passive(template).encode()
    assert b'20261216d2_selected' in tx['revert.sh'] and b'15z6_selected' not in tx['revert.sh']
    if not m['extra']['six_drive']:
        assert not trial and b'no_six_drive' not in tx['activate.sh']
        assert not any(x in flat['DriveAttach.qml'] for x in (b'Binding {',b'drive_diag',b'MouseArea',b'TapHandler'))
        assert {k for k in flat if k.endswith(('.qml','.js')) and flat[k]!=baseline[k]}=={'DriveAttach.qml'}
        assert files[m['player']]==baseline[Path(base['player']).name]
        for f in (24,25,30,50):
            assert flat[f'libx2v_quality{f}_{v}.so']==baseline[f'libx2v_quality{f}_{BASE_ID}.so']
        return dict(version=v,sha256=m['sha256'],transfer_sha256=t['sha256'],depends_on=BASE_ID,
                    state='single UI file tested in D2; full package not published',installed=False,
                    may_publish_now=False,unchanged_receivers=[24,25,30,50]),flat
    assert b'still_six_drive' in flat['main.qml'] and b'still_six_drive' in flat['supervisor.sh']
    assert flat['six-session.sh'].count(b' -m do_exposure_extended2 ')==1
    for k in ('session.sh','supervisor.sh','six-job.sh','main.qml','SixDrive.qml'):
        assert b' -m do_exposure_extended2 ' not in flat[k]
    assert b'six_drive' in flat['main.qml'] and b'x2vSelectSix' in flat['VideoDriveGrid.qml']
    if v=='20261217a7':
        assert flat['SixDrive.qml']==(HERE/'SixDrive.qml').read_bytes()
        assert m['extra']['six_guard_mode']==2 and m['extra']['six_guard_bits']==16
        assert b'guardMode: HblmTypes.E_DriveModes_SelfTimer' in flat['main.qml']
        assert b'!root.sixIndicator && root.infoVisible' in flat['X2VLiveViewOverlay.qml']
        for k in ('six-job.sh','six-session.sh'):
            assert b'E_DriveModes_SelfTimer(2)' in flat[k] and b'E_StreamGroup_Still16bit(0)' in flat[k]
        assert b'dg_bits & 4' in flat['six-session.sh']
        assert b'dg_bits & 64' in flat['session.sh']
    elif trial:
        assert m['sha256']=='cdd1d6ca7530834a57751cb2e30d0df56369f0c9f88528d61ff4aa4b84ccf875'
    assert (b'--hdr-motion' in files[m['player']])==trial
    assert (b'LivePairs' in flat['main.qml'])==trial
    assert (b'--hdr-dir' in flat['supervisor.sh'])==trial
    assert ('C2Surface.qml' in flat)==trial
    assert sha(files[m['player']])==m['extra']['player_sha']
    assert flat['g50.conf']==baseline['g50.conf']
    for f in (24,25,30,50):
        payload=flat[f'libx2v_quality{f}_{v}.so']
        assert sha(payload).encode() in flat['session.sh']
        is_monitor=trial and f==24
        writer=(v in ('20261217a5','20261217a6','20261217a7') and f==30)
        if writer:
            cfg=OUT/'capture'
            if v in ('20261217a6','20261217a7'):
                assert m['extra'].get('writer30')=='adaptive-32-128-v2'
                assert m['extra']['writer30_reserve_mib']==160
                cfg=cfg/'a6'
            else:
                assert m['extra'].get('writer30')=='adaptive-32-128-v1'
            assert b'fail no_30_burst' in tx['activate.sh']
            assert sha(payload)==read(cfg/'stall30/build.json')['library']
            assert b'first_drop_callback' in payload and b'ring_wait_peak_us' in payload
        assert (payload!=baseline[f'libx2v_quality{f}_{BASE_ID}.so'])==(is_monitor or writer)
        assert (b'/tmp/x2v-live/monitor' in payload)==is_monitor
    if not trial:
        proof=read(root/'tally.json')
        assert proof['sha256']==m['sha256']
        assert proof['baseline']['30']['normal'][1][0]=='#000000'
        assert set(proof['candidate'])=={'24','25','30','50'}
        for tests in proof['candidate'].values():
            assert len(tests)==12 and all(x[0]=='#ed353d' for x in tests['normal'])
            assert all(c[1][0]!='#ed353d' for n,c in tests.items() if n!='normal')
        assert b'fail no_six_drive' in tx['activate.sh']
        assert b'hdrTrial' not in flat['main.qml']
        assert b'x2vHdrNextClip' not in flat['VideoGallery.qml']
    else:
        assert flat['LivePairs.qml']==(HERE/'LivePairs.qml').read_bytes()
        retained=read(root/'retained.json')
        assert retained['package']==m['sha256'] and retained['reason']=='lut-timeout'
        assert retained['headChangeBlocked'] and retained['retained']>=1
        swap=read(root/'present.json')
        assert swap['package']==m['sha256'] and swap['sent']==swap['received']==swap['ack']==52
        assert [u[2]for u in swap['edges']if u[1]=='high']==[True,False]
        assert [u['frame']for u in swap['present']]==list(range(1,104,2))
        assert read(OUT/'monitor/interrupted-v3.json')['adapter']==sha(flat['LivePairs.qml'])
        q=read(root/'live-tests.json')
        assert all(sha(flat[k])==h for k,h in q['components'].items())
        assert all(not e['shared'] and e['released'] for e in q['cases'][2:])
        r=read(OUT/'monitor/cadence-t8.json')
        assert r['package_sha256']==m['sha256'] and r['sent']==r['received']==r['acked']==52
        assert r['skipped']==r['late']==0 and r['exits']==['monitor-stalled']
    qa=[read(path)for path in (OUT/'regress').glob(v+'-*/result.json')]
    assert any(a['package']['sha256']==m['sha256'] and not a['findings'] and not a['overrides'] for a in qa)
    assert read(root/'drive-preference.json')['requests']==2
    doc=dict(version=v,state='offline only',sha256=m['sha256'],transfer_sha256=t['sha256'],files=len(files),
             hdr_trial=trial,may_publish_now=False,installed=False,depends_on=BASE_ID,
             unchanged_receivers=[25,30,50] if trial else [24,25,50])
    return doc,flat

def verify():
    b=read(BASE/'manifest.json')
    assert sha((BASE/b['package']).read_bytes())==b['sha256']=='90b7775fa1c54109d0e4af73878b26c987c85aed2729627570e24861297612b1'
    old={Path(k).name:v for k,v in extract(BASE/b['package']).items()}
    p,_=check('20261217p1',b,old)
    d,a=check('20261217a7',b,old)
    archive=OUT/'20261217a6/release/x2v-20261217a6-package.tar'
    assert sha(archive.read_bytes())=='09f9e6771aa93274b96ee2ba3bba9ed867186ca29c79dd123c5e7ab4a3132e33'
    previous={Path(k).name:v for k,v in extract(archive).items()}
    for f in (24,25,30,50):
        assert a[f'libx2v_quality{f}_20261217a7.so']==previous[f'libx2v_quality{f}_20261217a6.so']
    assert a['session.sh'].replace(b'20261217a7',b'20261217a6')==previous['session.sh']
    h,t=check('20261217t8',b,old)
    for key in ('DriveAttach.qml','VideoDriveGrid.qml','af-watch.sh','BodyKeys.qml'):
        assert a[key]==t[key],key
    jobs=read(OUT/d['version']/'job-tests.json')
    assert jobs['archive']==d['sha256'] and len(jobs['drive'])+len(jobs['legacy'])==34
    assert jobs['drive']['slow']==11 and jobs['drive']['depth']==22
    r=dict(baseline=b['version'],device_access=False,candidates=[p,d,h],
           six_mock_cases=34,required_manual=['physical shutter','six images and optical check',
           'memory and 30p repeated ID continuity','temperature and ID continuity','actual IBIS travel and focus','screen and playback'])
    print(json.dumps(r))
    (OUT/'verified.json').write_text(json.dumps(r,indent=2)+'\n')
if __name__=='__main__':
    if not __debug__:raise SystemExit('verification requires assertions')
    verify()
