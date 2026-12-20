"""Prepare a new test release from the exact Z8 assets, keeping Z6 as the boot fallback."""
import sys, json, tarfile, tempfile, subprocess
from switch import HERE,one
import switch,af,rate,levels,player_ui,ratio
from pathlib import Path
sys.path.insert(0,str(HERE.parent/'install-20261215q'))
import make as maker
from make import sha,hashes,read
ROOT=HERE.parents[2]
L=ROOT/'local-verification'
SRC=L/'next-20261215/20261215z8/release'
E=L/'recovery-20261216'
Z=read(SRC/'manifest.json')
ORIG=Z['version']
FALLBACK=read(ROOT/'releases/x2v-20261215z6-boot/manifest.json')
VERSION=sys.argv[1] if __name__=='__main__' and len(sys.argv)==2 else '20261216d2'
WAIT32=VERSION=='20261216d2'
MOTION_TRIAL=VERSION in ('20261216c8','20261216c9')
RAW_SLOTS=8 if WAIT32 or MOTION_TRIAL or VERSION in ('20261216c7','20261216d1') else 5
GAP_PROBE=VERSION in ('20261216c6','20261216c7')
PLAY_PROBE=GAP_PROBE or MOTION_TRIAL or VERSION in ('20261216c2','20261216c3','20261216c4','20261216c5')
assert WAIT32 or PLAY_PROBE or VERSION in ('20261216b1','20261216b2','20261216b3','20261216b4','20261216b5','20261216b6','20261216b7','20261216c1','20261216d1')
TRACE=VERSION in ('20261216b2','20261216b3')
PREFIX=VERSION not in ('20261216b1','20261216b2')
WITNESS=VERSION=='20261216c1'
PANEL=WITNESS or VERSION=='20261216b6'
FIELD=WAIT32 or VERSION in ('20261216b5','20261216b7','20261216d1')
NEW_CATALOG=VERSION!='20261216b1'
HIGHLIGHT_MATCH=NEW_CATALOG
PLAYER='/system/bin/x2v_prr_play_'+VERSION
OUT=E/VERSION
def fresh(s):return s.replace(ORIG,VERSION)
D=fresh(Z['session']).rsplit('/',1)[0]
G0='/blackbox/x2v-native-20261011/gui-startup-'+ORIG
G=fresh(G0)
RATE50='/system/lib64/libx2v_quality50_'+VERSION+'.so'
CONF=D+'/g50.conf'
def get_pkg():
    assert Z['requires']==FALLBACK['version']==Z['fallback']=='20261215z6'
    assert FALLBACK['sha256']==Z['parent_sha'] and len(G0)==len(G)
    assert sha((SRC/Z['package']).read_bytes())==Z['sha256']=='7e74d877830b348c29b9596f9fa0c9f289fba866fb2ee4d12b4593ce15394bd8'
    with tarfile.open(SRC/Z['package'])as t:
        old={m.name[7:]:t.extractfile(m).read() for m in t if m.isfile()}
    assert {k:sha(v)for k,v in old.items()}==Z['files']
    return old
def payload():
    old=get_pkg()
    files={}
    for k,b in old.items():
        if k==Z['stub']:continue
        if k==Z['loader']:b=one(b,G0.encode('utf-16le'),G.encode('utf-16le'))
        elif k.endswith('.sh'):b=fresh(b.decode()).encode()
        files[fresh(k)]=b
    session=fresh(Z['session']);supervisor=fresh(Z['supervisor']);loader=fresh(Z['loader'])
    sess=files[session].decode()
    sys.path.insert(0,str(HERE/'audit-af'))
    from preference_ack import daemon
    pref=D+'/x2v_vot_preference_daemon_20261113f_z.sh'
    previous=sha(files[pref])
    files[pref]=daemon(files[pref].decode()).encode()
    sess=one(sess,previous+'  $PREF_DAEMON',sha(files[pref])+'  $PREF_DAEMON')
    for r in [24,25,30,50]:
        loc=E/'receivers'/('50-budget' if r==50 else str(r))
        if r==50 and TRACE:loc=E/'audit-af/queue'
        if r==50 and PREFIX:loc=(loc/'prefix') if TRACE else E/'receivers/50-aligned'
        if r==50 and WAIT32:
            loc=E/'receivers/50-wait32'
            item=read(loc/'receipt.json')
            assert item['slot_ms']==32 and item['slot_sha']==sha((loc/'slot_wait.h').read_bytes())
            assert item['binary']=='463019d65f4f1bc8c7515dbeef353596452cbdd40e15b68a93712f5785934821'
        basename='g50.so' if r==50 else f'quality{r}.so'
        blob=(loc/basename).read_bytes()
        proof=read(loc/'receipt.json')
        dest=f'/system/lib64/libx2v_quality{r}_{VERSION}.so'
        assert b'raw_mass' in blob and b'floor_count' in blob
        if r==50:
            assert proof['geometry']==[3888,2912,50] and proof['driver']==20 and proof['monitor']==25
            assert sha(blob)==proof['binary']
            if GAP_PROBE:
                testdir=E/'audit-af/queue/gap'
                index=read(testdir/'receipt.json')
                assert index['abi_unchanged'] and index['baseline']==sha(blob)
                blob=(testdir/'diagnostic.so').read_bytes()
                assert sha(blob)==index['candidate']=='d670faf0f3b31f9a3a060b4fe6b0f1fd98ab905b04433a5a9c4702f24b1c94e7'
            files[CONF]=(loc/'view.conf').read_bytes()
            assert sha(files[CONF])==proof['config']
            if RAW_SLOTS!=5:
                assert (PLAY_PROBE and not FIELD) or VERSION=='20261216d1' or WAIT32
                boundary=b'[normal_liveview_raw_calib:liveview_raw]'
                whole=files[CONF]
                assert whole.count(boundary)==1
                head,body=whole.split(boundary)
                port,next_section=body.split(b'\n[',1)
                assert all(k in port for k in (b'3920,2946',b'EAGLE2_PORT_BOUT0',b'DCAM_FPS_5000',b'DUSS_PIXFMT_RAW16_OPAQUE'))
                port=one(port,b'buffer_nr = 5',b'buffer_nr = '+str(RAW_SLOTS).encode())
                files[CONF]=head+boundary+port+b'\n['+next_section
                assert sum(x!=y for x,y in zip(whole,files[CONF]))==1
            sess=rate.session(sess,dest,sha(blob),CONF,sha(files[CONF]))
        else:
            assert proof['product']==sha(blob) and proof['baseline']==sha(files[dest])
            sess=one(sess,proof['baseline'],sha(blob))
        files[dest]=blob
    files[session]=ratio.session(sess).encode()
    files[D+'/allow-auto6']=b'1\n'
    files[PLAYER]=player_ui.release(HIGHLIGHT_MATCH).read_bytes()
    sup=one(files[supervisor].decode(),Z['files'][Z['loader']],sha(files[loader]))
    sup=player_ui.supervisor(rate.supervisor(switch.supervisor(sup)),PLAYER)
    files[supervisor]=ratio.startup(ratio.supervisor(sup)).encode()
    if NEW_CATALOG:
        sys.path.insert(0,str(HERE/'audit-play/catalog'))
        import mixed_catalog
        files[supervisor]=mixed_catalog.supervisor(files[supervisor].decode()).encode()
        k=D+'/flat.awk'
        files[k]=mixed_catalog.index(files[k].decode()).encode()
    import fresh_snapshot
    for key,transform in {
        'RecordingProfiles.qml':rate.profiles,'FirstReceipt.js':rate.transform_clock,
        'ModeTransitionGate.js':switch.gate,'ExposureAssistData.js':levels.decoder,
        'TouchTrackingController.js':af.controller,'VideoTouchTracking.qml':af.tracker,
        'VideoPlaybackControls.qml':player_ui.controls,'PrrFrameSurface.qml':player_ui.surface,
        'main.qml':lambda s:fresh_snapshot.telemetry(af.main(rate.gui(s))),
    }.items():
        name=G+'/'+key
        files[name]=transform(files[name].decode()).encode()
    sys.path[:0]=[str(HERE/'audit-play'),str(HERE/'audit-af')]
    import play_audit, exit_guard, fence, swap_trial
    # Do not include alternate experimental render timing in the field image.
    bridge=swap_trial.TRANSFORMS if TRACE or VERSION=='20261216b1' else {}
    for key,fn in [*play_audit.TRANSFORMS.items(),*exit_guard.TRANSFORMS.items(),*bridge.items(),
                   ('main.qml',fence.main),('VideoTouchTracking.qml',fence.tracker)]:
        name=G+'/'+key
        files[name]=fn(files[name].decode()).encode()
    if PANEL:
        assert not FIELD
        sys.path.insert(0,str(HERE/'audit-hdr/panel'))
        import b5_panel
        original={k:files[G+'/'+k] for k in ('main.qml','X2VMainContent.qml')}
        test=b5_panel.changes(original)
        if WITNESS:
            sys.path.insert(0,str(HERE/'audit-hdr/stream'))
            import hdr_window_witness as witness
            frame=witness.frame(test['PanelFrame.qml'])
            snap=(HERE/'panel_readback.inc').read_bytes()
            test['PanelFrame.qml']=frame[:-2]+snap+b'\n}\n'
        # No visible control in the temporary diagnostic; trigger on request only.
        test['PanelProbe.qml']=one(test['PanelProbe.qml'],
            b'visible: probe.permitted && !!probe.pair', b'visible: false')
        test['main.qml']=one(test['main.qml'],b'Album|Refresh|Once|Back|Status',
            b'Album|Refresh|Once|Back|Status|Exit')
        test['X2VMainContent.qml']=one(test['X2VMainContent.qml'],
            b'if (name==="hdrAlbum")',b'''if (name==="hdrExit") {
            if (!root.x2vPhotoAvailable || !root.visible || root.state!=="browse_view" ||
                mainViewModel.screenEVF || !mainViewModel.showWindow) return false;
            x2vHdrReturn();
            mainViewModel.toggle_screen("browse_view", {});
            return true;
        }
        if (name==="hdrAlbum")''')
        if WITNESS:
            # Reissuing browse_view re-enters it. Return via the stock
            # live-view request used outside this diagnostic.
            test['X2VMainContent.qml']=one(test['X2VMainContent.qml'],
                b'x2vHdrReturn();\n            mainViewModel.toggle_screen("browse_view", {});',
                b'x2vHdrReturn();\n            return false;')
        files.update({G+'/'+k:v for k,v in test.items()})
    if PLAY_PROBE:
        assert not PANEL and not FIELD
        import video_hdr
        video_hdr.integrate(files,G,PLAYER,supervisor,VERSION)
    f=G+'/FileRequests.js'
    files[f]=af.requests(files[f].decode(),'\n'.join(v.decode() for k,v in files.items() if k.endswith('.qml'))).encode()
    rate.test_clock(files[G+'/FirstReceipt.js'].decode())
    boot,stub=fresh(Z['boot']),fresh(Z['stub'])
    # The Z8 parent was only used for hot trials. Only the real boot selector
    # grants the cold handoff, never a manually started overlay.
    if FIELD:
        start=('exec /system/bin/sh '+stub).encode()
        files[boot]=one(files[boot],start,b'export X2V_COLD_WINDOW=$$\n'+start)
    run={k:v for k,v in Z['runtime'].items()if k not in Z['files'] and k!=Z['player']}
    run.update({k:sha(v) for k,v in files.items() if k!=boot})
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(run)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+FALLBACK['boot']+'\nfi\nexec /system/bin/sh '+supervisor+'\n').encode()
    report=dict(Z,version=VERSION,files={k:sha(v)for k,v in files.items()},runtime=run,
        session=session,loader=loader,boot=boot,supervisor=supervisor,stub=stub,watch=fresh(Z['watch']),
        player=PLAYER,trial_sha=None,extra=dict(Z['extra'],sensor50=True,denoise50=False,rate50='experimental-volatile',
            predecessor_sha=Z['sha256'],playback='msdec-motion8-pause4-banks-shoulder',levels='observed-mass-v1'))
    report['extra'].update(queue_trace=TRACE,catalog_mixed=NEW_CATALOG,highlight_match=HIGHLIGHT_MATCH,split_header=PREFIX)
    if PANEL:report['extra']['panel_diagnostic']=True
    if PLAY_PROBE:report['extra']['play_probe']=True
    if MOTION_TRIAL:report['extra']['motion_probe']=True
    if GAP_PROBE:report['extra']['capture_probe']=True
    if RAW_SLOTS!=5:report['extra']['source_slots_50']=RAW_SLOTS
    if WAIT32:report['extra']['slot_wait_ms_50']=32
    assert not any(ORIG in k for k in run)
    return files,report
def tool(name):
    raw=(SRC/name).read_bytes()
    assert sha(raw)+'  '+name in (SRC/'tools.sha').read_text().splitlines()
    return fresh(raw.decode())
def installers(m):
    a=tool('activate.sh').replace(Z['player'].split('/')[-1],PLAYER.split('/')[-1])
    a=one(a,'    for dst in /system/bin/',f'    for dst in {PLAYER} {RATE50} /system/bin/')
    anchor='    mv "payload$G" "$G"'
    a=one(a,anchor,'''    for extra in g50.conf allow-auto6;do
        [ ! -e "$D/$extra" ] || fail stage_exists
        mv "payload$D/$extra" "$D/$extra"
    done
'''+anchor)
    if not FIELD:a=one(a,'\npublish)\n','\npublish)\n    fail diagnostic_only\n')
    if FIELD and RAW_SLOTS==8:
        a=one(a,'    [ "$(cat accepted-drive)" = PASS ] || fail no_drive',
            '    [ "$(cat accepted-drive)" = PASS ] || fail no_drive\n    [ "$(cat pass-50)" = PASS-50 ] || fail no_pass_50')
    qa=tool('qa_release.sh')
    left,right=qa.split('    restore) player=')
    qa=left+'    restore) player='+right.replace(Path(Z['player']).name,Path(PLAYER).name)
    assert 'test) player='+Path(Z['player']).name in qa and 'restore) player='+Path(PLAYER).name in qa
    return {'activate.sh':a,'qa_release.sh':qa,'launch.sh':tool('launch.sh'),'preflight.sh':tool('preflight.sh'),
        'runtime.sha':hashes(m['runtime']),'payload.sha':hashes(m['files'],'payload')}
def build():
    maker.payload=payload;maker.installers=installers
    maker.V=VERSION;maker.G=G;maker.B=OUT;maker.OUT=OUT/'release'
    with tempfile.TemporaryDirectory()as d:
        maker.HERE=Path(d)
        for name in ('revert.sh','rates.sh'):
            (maker.HERE/name).write_text(tool(name))
        maker.build()
if __name__=='__main__':build()
