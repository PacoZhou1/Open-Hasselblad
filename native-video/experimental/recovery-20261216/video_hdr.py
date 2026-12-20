"""A test-only real playback bridge. Not used by the approved startup image."""
import sys,hashlib,json
from pathlib import Path
from switch import one,HERE
OUT=HERE.parents[2]/'local-verification/recovery-20261216'
PLAY=HERE/'audit-play/hdr-output'
STREAM=HERE/'audit-hdr/stream'
sys.path[:0]=[str(PLAY),str(STREAM),str(HERE/'audit-af/dr-sensor')]
import guard_wire
import c2_gate

def dr(main,decoder):
    main,decoder=guard_wire.bind_guard(main,decoder)
    key='prrMeter:'
    assert main.count(key)==1
    main=one(main,key,'rawGuard:root.rawGuardStatus, hdrOffered:rgbSurface.hdrOffered, hdrSeen:rgbSurface.hdrSeen, hdrGen:rgbSurface.lastGeneration, '+key)
    return main,decoder

def transform(main):
    marker='\n                else if (cmd === "gallery")'
    main=one(main,marker,(HERE/'play_hdr_trial.inc').read_text()+marker)
    marker='    PrrFrameSurface {'
    main=one(main,marker,'''    property bool hdrTrial: false
    property bool hdrReadback: false
'''+marker)
    allowed='''recorder.videoMode && videoGallery.visible && playbackController.active &&
                   (rec.phase==="idle" || rec.phase==="saved") && rec.fresh && !rec.usbHold &&
                   !isUsbQuestion && !modeTransition.active && !root.settingsOpen &&
                   !root.shutterAwait && !root.sixWaiting && !rgbSurface.closing &&
                   !!mainContentLoader.item && mainContentLoader.item.x2vVideoPageSafe &&
                   FocusProxy.Gui.popup_state===HblmTypes.E_GuiPopupState_None'''
    return c2_gate.main(main,active="root.hdrTrial",diagnostic="root.hdrReadback",allowed=allowed)

def integrate(files,gui,player,supervisor,version):
    locked_trial=version=='20261216c9'
    motion_trial=version=='20261216c8' or locked_trial
    if version=='20261216c7' or motion_trial:
        version='20261216c6'
    sys.path.insert(0,str(PLAY/'still-player-tight'))
    import player_ui, tight
    candidate='motion-hdr' if motion_trial else 'still-player-tight'
    if locked_trial:candidate+='/reclaim'
    path=OUT/'audit-play/hdr-output'/candidate/'x2v_prr_play'
    receipt=json.loads((path.parent/'receipt.json').read_text())
    assert receipt['sdr_copy'] is False and receipt['static_pairs']==1 and receipt['reserve_bytes']>=8<<20
    assert all(hashlib.sha256((PLAY/candidate/f).read_bytes()).hexdigest()==sig
               for f,sig in receipt['transforms'].items())
    files[player]=player_ui.release(True,path).read_bytes()
    files[supervisor]=one(files[supervisor],b'--compact-motion --dir "$PLAYDIR"',
                          b'--compact-motion --hdr-dir /tmp/x2v-prr-hdr --dir "$PLAYDIR"')
    def apply(name,func):
        k=gui+'/'+name
        files[k]=func(files[k].decode()).encode()
    apply('X2VMainContent.qml', c2_gate.content)
    apply('PrrFrameSurface.qml', tight.surface)
    apply('VideoGallery.qml', c2_gate.gallery)
    m=gui+'/main.qml'
    e=gui+'/ExposureAssistData.js'
    main,decoder=dr(files[m].decode(),files[e].decode())
    files[e]=decoder.encode()
    files[m]=transform(main).encode()
    if version in ('20261216c5','20261216c6'):
        k=gui+'/X2VMainContent.qml'
        files[k]=one(files[k],b'    property bool x2vSuspendBrowse:',(HERE/'hdr_stock.inc').read_bytes()+b'    property bool x2vSuspendBrowse:')
        marker=b'                else if (/^hv(Enable|Read|Off|Pause|Resume|End|Seek|Clip)'
        files[m]=one(files[m],marker,b'''                else if (/^hvAlbum[0-9]{1,9}$/.test(cmd)) {
                    if (mainContentLoader.item && !recorder.videoMode && !modeTransition.active &&
                        !root.shutterAwait && !root.sixWaiting && !rec.usbHold && !root.settingsOpen &&
                        rec.mode==="photo" && rec.session==="down" && !videoGallery.visible &&
                        FocusProxy.Gui.popup_state===HblmTypes.E_GuiPopupState_None)
                        mainContentLoader.item.x2vAskBrowse();
                }
'''+marker)
        files[m]=one(files[m],b'hdrOffered:rgbSurface.hdrOffered,',
                     b'hdrTable:mainContentLoader.item ? mainContentLoader.item.x2vPanelSnapshot() : null, hdrOffered:rgbSurface.hdrOffered,')
    if version=='20261216c6':
        files[m]=one(files[m],b'import com.hasselblad.proxies as FocusProxy',
                     b'import com.hasselblad.constants as HdrStock\nimport com.hasselblad.proxies as FocusProxy')
        files[m]=one(files[m],b'    property bool hdrTrial: false',
                     b'    readonly property string x2vEarlyTable: String(HdrStock.Constants.hdrFullsizeLut)\n    property bool hdrTrial: false')
    for name in ['C2HdrWindow.qml','C2Surface.qml','StreamPair.js']:
        source=(STREAM/name).read_bytes()
        if version=='20261216c3':
            import c3
            source=c3.build(name,source)
        if version in ('20261216c4','20261216c5','20261216c6'):
            import hdr_demand
            source=hdr_demand.build(name,source)
            if version=='20261216c5' and name=='C2HdrWindow.qml':
                source=one(source,b'if (!view.ready && !view.canWarm) return;',b'if (!view.ready) return;')
            if version=='20261216c6':
                import paired_surface
                source=paired_surface.build(name,source)
        files[gui+'/'+name]=source
    if motion_trial:
        assert receipt['motion'] and receipt['motion_pairs']==3 and b'--hdr-motion' in files[player]
        add_motion(files,gui,supervisor)
        if locked_trial:
            sys.path.insert(0,str(STREAM/'motion/c8'))
            import locked
            for name in ('main.qml','C2HdrWindow.qml','C2Surface.qml'):
                k=gui+'/'+name
                files[k]=locked.build(name,files[k])

def add_motion(files,gui,supervisor):
    import importlib.util
    sys.path.insert(0,str(STREAM/'motion'))
    import motion_window,carry
    spec=importlib.util.spec_from_file_location('x2v_pair_pipeline',PLAY/'motion-hdr/motion.py')
    motion=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(motion)
    k=gui+'/PrrFrameSurface.qml'
    files[k]=motion.surface(files[k].decode()).encode()
    k=gui+'/main.qml'
    files[k]=motion.main(files[k].decode()).encode()
    for name in ('main.qml','C2HdrWindow.qml','C2Surface.qml','StreamPair.js'):
        k=gui+'/'+name
        files[k]=carry.build(name,motion_window.build(name,files[k]))
    for name,source in motion_window.assets().items():
        k=gui+'/'+name
        assert k not in files
        files[k]=source
    # Source time and on-screen motion are different. Keep cheap trial
    # counters only on unique matching frameSwapped observations.
    m=gui+'/main.qml'
    files[m]=one(files[m],b'prrMeter: root.prrMeter(),',
                 b'prrMeter: root.prrMeter(), hdrMotion: videoHdr.view?videoHdr.view.stats():null, hdrEpoch:videoHdr.gateEpoch, hdrShowing:videoHdr.showing,')
    w=gui+'/C2Surface.qml'
    files[w]=one(files[w],b'    function presented() {',b'''    property var measures: ({first:0,last:0,count:0,firstIndex:-1,lastIndex:-1,maxGap:0,rewind:0,miss:0})
    function stats() {
        var s=measures;
        return {accepted:acceptedCount,loaded:loadedCount,shown:submittedCount,stale:staleCount,
            motionCount:s.count,elapsed:s.last-s.first,first:s.firstIndex,last:s.lastIndex,
            age:lastAge,phase:lastPhase,maxGap:s.maxGap,miss:s.miss,rewind:s.rewind,
            selected:lastIndex,visible:control.showing,hostFocus:!!hostWindow.activeFocusItem};
    }
    function presented() {''')
    files[w]=one(files[w],b'        ++submittedCount;',b'''        ++submittedCount;
        if (control.diagnostic && snap.phase==="playing") {
            var m=measures,ts=Date.now();
            if (!m.count){m.first=ts;m.firstIndex=snap.frameIndex;}
            else {
                m.maxGap=Math.max(m.maxGap,ts-m.last);
                var delta=snap.frameIndex-m.lastIndex;
                if (delta<=0) ++m.rewind;
                else m.miss+=delta-1;
            }
            m.count++;m.last=ts;m.lastIndex=snap.frameIndex;
        }''')
    files[supervisor]=one(files[supervisor],b'--hdr-dir /tmp/x2v-prr-hdr --dir',
                          b'--hdr-dir /tmp/x2v-prr-hdr --hdr-motion --dir')
