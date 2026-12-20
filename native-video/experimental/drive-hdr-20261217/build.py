"""Assemble a reversible candidate from exactly the installed D2. Never contacts hardware."""
import hashlib,json,os,re,sys,tarfile,tempfile,subprocess
from pathlib import Path
from drive_six import HERE,one
import drive_six
ROOT=HERE.parents[2]
PREV=ROOT/'releases/x2v-20261216d2-field'
OUT=ROOT/'local-verification/drive-hdr-20261217'
REC=OUT.parent/'recovery-20261216'
sys.path[:0]=[str(HERE/'regress'),str(HERE/'playback'),str(HERE.parent/'install-20261215q')]
import make,receipts,exposure_edges,guard
from make import sha,read,hashes
BASE='20261216d2'
PINS={BASE:'90b7775fa1c54109d0e4af73878b26c987c85aed2729627570e24861297612b1',
      '20261216c9':'566fd4ef139b111ad5ff19a6cf9038404d60fb074d65fbdaf20e471d8593477d'}

def source(rel):
    m=read(rel/'manifest.json')
    pkg=rel/m['package']
    assert sha(pkg.read_bytes())==m['sha256']==PINS[m['version']]
    with tarfile.open(pkg)as t:
        imgs={v.name[7:]:t.extractfile(v).read()for v in t if v.isfile()}
    assert {k:sha(b)for k,b in imgs.items()}==m['files']
    return m,imgs

def rename(s,v):
    return s.replace(BASE,v).replace('20261215z6',BASE)

def icon_bytes():
    os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software')
    from test_drive import glyph
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/'drive.png'
        assert glyph().save(str(f))
        return f.read_bytes()

def candidate(v, *, hdr=False, player=None, monitor=False):
    assert re.fullmatch(r'20261217[apt]\d',v)
    assert not monitor or hdr
    assert hdr==(v[8]=='t')
    parent,old=source(PREV)
    G0=next(x.rsplit('/',1)[0] for x in old if x.endswith('/main.qml'))
    sub=lambda t:rename(t,v)
    G=sub(G0)
    paths={k:sub(parent[k]) for k in ['session','watch','player','supervisor','stub','boot','loader']}
    loader,supervisor,session,boot,stub=[paths[k]for k in ['loader','supervisor','session','boot','stub']]
    assert len(G)==len(G0)
    files={sub(k):sub(b.decode()).encode() if k.endswith('.sh') else b for k,b in old.items()}
    original=files[loader]
    files[loader]=one(original,G0.encode('utf-16le'),G.encode('utf-16le'))
    files[supervisor]=one(files[supervisor],sha(original).encode(),sha(files[loader]).encode())
    folder=supervisor.rsplit('/',1)[0]
    if hdr:
        proof,c9=source(REC/'20261216c9/release')
        assert proof['extra']['motion_probe']
        C=next(x.rsplit('/',1)[0] for x in c9 if x.endswith('/main.qml'))
        for name in ('C2HdrWindow.qml','C2Surface.qml','StreamPair.js','MotionPair.qml','PrrFrameSurface.qml',
                     'X2VMainContent.qml','VideoGallery.qml','ExposureAssistData.js','main.qml'):
            files[G+'/'+name]=guard.build(name,c9[C+'/'+name])
        a=next(x for x in c9[proof['supervisor']].decode().splitlines() if '--hdr-motion' in x)
        assert '--compact-motion' in a and '--hdr-dir' in a
        oldline=next(x for x in files[supervisor].decode().splitlines() if '--compact-motion' in x)
        files[supervisor]=one(files[supervisor],oldline.encode(),a.encode())
        files[paths['player']]=c9[proof['player']]
    if player:
        exe=Path(player).read_bytes()
        assert exe[:4]==b'\x7fELF' and exe[18:20]==b'\xb7\x00'
        assert (b'--hdr-motion' in exe)==hdr and b'--compact-motion' in exe
        files[paths['player']]=exe
    def adapt(k,fn):
        files[k]=fn(files[k].decode()).encode()
    if v[8] != 'p':
        for mapping in [receipts.TRANSFORMS,exposure_edges.TRANSFORMS,{
            'DriveAttach.qml':drive_six.attach,'VideoDriveGrid.qml':drive_six.grid,
            'main.qml':drive_six.main,'X2VLiveViewImage.qml':drive_six.live,'X2VLiveViewOverlay.qml':drive_six.overlay}]:
            for name,fn in mapping.items():adapt(G+'/'+name,fn)
        files[G+'/SixDrive.qml']=(HERE/'SixDrive.qml').read_bytes()
        files[G+'/assets/x2v_drive_six.png']=icon_bytes()
        adapt(supervisor,drive_six.supervisor)
        adapt(folder+'/six-job.sh',drive_six.worker)
        adapt(folder+'/six-session.sh',lambda s:drive_six.session(s,files[session].decode()))
    if v not in ('20261217a2','20261217t5'):
        from drive_focus.passive import passive
        adapt(G+'/DriveAttach.qml',passive)
    burst30=v=='20261217a7'
    if burst30:
        from capture.bundle import integrate as add_writer
        add_writer(OUT,files,session,v)
        from capture.bridge import tally
        adapt(G+"/main.qml",tally)
    if monitor:
        from live import integrate
        integrate(v,files,G,paths)
    assert not any(b'20261216c9' in data for data in files.values())
    assert files[boot].count(parent['boot'].encode())==2
    for rate in (24,25,30,50):
        orig=f'/system/lib64/libx2v_quality{rate}_{BASE}.so'
        if not ((monitor and rate==24) or (burst30 and rate==30)):
            assert files[sub(orig)]==old[orig]
    run={k:h for k,h in parent['runtime'].items() if k not in old}
    run.update({k:sha(b) for k,b in files.items() if k not in [boot,stub]})
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(run)+
                 'X2V_FILES\nthen\n    exec /system/bin/sh '+parent['boot']+'\nfi\nexec /system/bin/sh '+supervisor+'\n').encode()
    extra=dict(parent['extra'],predecessor_sha=parent['sha256'],six_drive=True,mode_6_guard=True,
               af_pref_ack=True,levels='exclusive-raw-endpoints',rolloff=bool(player),
               monitor_trial=monitor,play_probe=hdr,motion_probe=hdr,diagnostic_only=hdr)
    if burst30:extra.update(writer30='adaptive-32-128-v1',first_frame='ticket-bound-handoff')
    if burst30:extra.update(writer30='adaptive-32-128-v2',writer30_reserve_mib=160,
                            six_guard_mode=2,six_guard_bits=16)
    if v[8]=='p':
        assert not (hdr or player or monitor)
        extra=dict(parent['extra'],predecessor_sha=parent['sha256'],six_drive=False,diagnostic_only=False)
    if v not in ('20261217a2','20261217t5'):
        extra['drive_button']='native-layout-passive-face'
    m=dict(parent,**paths,version=v,requires=BASE,fallback=BASE,parent_sha=parent['sha256'],
           extra=extra,files={k:sha(b)for k,b in files.items()},runtime=run)
    return files,m,G

def tool(v,name):
    body=(PREV/name).read_bytes()
    assert sha(body)+'  '+name in (PREV/'tools.sha').read_text().splitlines()
    return rename(body.decode(),v).replace('15z6_selected',BASE+'_selected').replace('reload 15z6','reload '+BASE).replace('Requires 15z6','Requires '+BASE)

def installer(m):
    v=m['version']
    tools={n:tool(v,n) for n in ['activate.sh','qa_release.sh','launch.sh','preflight.sh']}
    tools['qa_release.sh']=one(tools['qa_release.sh'],'test) player=x2v_prr_play_20261212b;',
                               'test) player=x2v_prr_play_'+BASE+';')
    if m['extra']['diagnostic_only']:
        tools['activate.sh']=one(tools['activate.sh'],'\npublish)\n','\npublish)\n    fail diagnostic_only\n')
    elif m["extra"]["six_drive"]:
        # The drive callbacks are new: never equate the video drive test with the 6-shot action.
        ref='    [ "$(cat accepted-drive)" = PASS ] || fail no_drive'
        tools['activate.sh']=one(tools['activate.sh'],ref,ref+
            '\n    [ "$(cat accepted-six-drive)" = PASS ] || fail no_six_drive')
    if m['extra'].get('writer30'):
        ref='    [ "$(cat accepted-six-drive)" = PASS ] || fail no_six_drive'
        tools['activate.sh']=one(tools['activate.sh'],ref,ref+
            '\n    [ "$(cat accepted-30-burst)" = PASS ] || fail no_30_burst')
    tools.update({'runtime.sha':hashes(m['runtime']),'payload.sha':hashes(m['files'],'payload')})
    return tools

def assemble(v):
    q=v[-2]
    hdr=q=='t'
    p='R' if hdr else 'P'
    source_dir=OUT/'playback/native'
    player=source_dir/p/'release-player'
    digest={'P':'05d5c8f4e9315a57e72a31cea834d1b69a8a43a7e1999bb0bdade74728c3e277',
            'R':'9a7cef201b70f836642a34b4cb00acb186b305dc8c47257f0916083669c85ac9'}
    if q=='p':
        player=None
    else:
        assert sha(player.read_bytes())==digest[p]
        assert read(source_dir/'players.json')['rolloff']==sha((HERE/'rolloff/x2v_rolloff.h').read_bytes())
    files,m,g=candidate(v,hdr=hdr,player=player,monitor=hdr and int(v[-1])>=2)
    m['extra']['player_sha']=sha(files[m['player']])
    make.payload=lambda:(files,m)
    make.installers=installer
    make.V=v;make.G=g;make.B=OUT/v;make.OUT=make.B/'release'
    with tempfile.TemporaryDirectory()as d:
        make.HERE=Path(d)
        for name in ('revert.sh','rates.sh'):(make.HERE/name).write_text(tool(v,name))
        make.build()
    return make.OUT

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run with assertions enabled')
    if len(sys.argv)!=2 or sys.argv[1] not in ('20261217p1','20261217a7'):
        raise SystemExit('build.py 20261217p1|20261217a7 (do not overwrite staged or historical packages)')
    print(assemble(sys.argv[1]))
