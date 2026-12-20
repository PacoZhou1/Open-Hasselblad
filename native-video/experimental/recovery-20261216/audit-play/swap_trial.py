"""Opt-in A7 display trial. Apply after play_audit; no new I/O routes."""
from play_audit import one


def surface(s):
    s=one(s,'    function applyState(st) {','''    property bool reportPrrState: false
    signal prrState(var snapshot)
    function applyState(st) {''')
    return one(s,'        if (phase !== "loading") deadline.stop();','''        if (reportPrrState) prrState(st);
        if (phase !== "loading") deadline.stop();''')


TRIAL=r'''    property int prrTrial: -1
    property int prrArmed: -1
    property int prrHeld: 0
    property int prrExpired: 0
    property var prrSupply: null
    function runPrrTrial(cmd) {
        var spec=/^playtest[0-9]+-([01])-([0-9]{1,5})$/.exec(cmd);
        if (!spec || !root.lastGuiCmd.startsWith("diag30:") || Date.now()>=root.telemetryUntil ||
            rec.busy || !rec.fresh || rec.usbHold || root.settingsOpen || shotDelay.running ||
            !playbackController.canOpen || playbackController.pendingOpenId) return false;
        var clip=playbackController.clips[Number(spec[2])];
        if (!clip || !/[.]mov$/i.test(String(clip.source))) return false;
        root.currentObservation=cmd;
        root.prrArmed=Number(spec[1]);
        videoGallery.visible=true;
        videoGallery.forceActiveFocus();
        var opened=playbackController.open(clip.id);
        root.prrArmed=-1;
        return opened;
    }
    function samplePrrState(st) {
        var v=prrSupply;
        if (!v || !measurePrr || !Array.isArray(st.frame_ms) || st.frame_ms.length!==5) return;
        if (v.generation!==st.generation && st.generation>0) {
            ++v.samples;
            for (var k=0;k<5;++k) {
                var ms=Number(st.frame_ms[k]);
                v.meanMs[k]+=(ms-v.meanMs[k])/v.samples;
                v.maxMs[k]=Math.max(v.maxMs[k],ms);
            }
        }
        v.generation=st.generation; v.phase=st.phase; v.index=st.index; v.count=st.count;
        v.width=st.width; v.height=st.height; v.fps=st.fps; v.skipped=st.playback_skipped;
        v.elapsedMs=st.elapsed_ms;
        v.published=st.phase==="ended" && !prrInterrupted ? st.count-st.playback_skipped : null;
    }
'''


GATE='''                    property var pendingImage: null
                    property double loadStarted: 0
                    property bool activeGate: root.prrTrial===1 && root.measurePrr && !root.prrInterrupted &&
                        videoGallery.visible && rgbSurface.activeSource!=="" && !rgbSurface.closing &&
                        (playbackController.phase==="playing" || playbackController.phase==="ended")
                    onActiveGateChanged: if (!activeGate && pendingImage) releaseImage(false)
                    Timer {
                        id: safetyRelease
                        interval:32; repeat:false
                        onTriggered:prrFrames.releaseImage(true)
                    }
                    Connections {
                        target:root
                        enabled:prrFrames.pendingImage!==null
                        function onPrrPresentedChanged() {
                            if (root.prrPresented===root.prrLatest)
                                prrFrames.releaseImage(false);
                        }
                    }
                    function releaseImage(expired) {
                        var img=pendingImage;
                        if (!img) return;
                        safetyRelease.stop();pendingImage=null;
                        if (expired) ++root.prrExpired;
                        if (!want || !videoGallery.visible || rgbSurface.closing ||
                            !rgbSurface.activeSource || img.status!==Image.Ready ||
                            img!==(front ? prrA : prrB)) return;
                        presentImage(img);
                        next();
                    }
                    function presentImage(img) {
                        front = img === prrB ? 1 : 0;
                        if (root.measurePrr) root.prrLatest = Number(String(img.source).split("?").pop());
                    }
'''


def main(s):
    marker='    property bool measurePrr: false'
    s=one(s,marker,TRIAL+marker)
    s=one(s,'            if (!root.measurePrr) return;','''            root.prrTrial = root.measurePrr ? root.prrArmed : -1;
            if (!root.measurePrr) return;
            root.prrHeld=root.prrExpired=0;
            root.prrSupply={samples:0,meanMs:[0,0,0,0,0],maxMs:[0,0,0,0,0],
                            loadCount:0,loadMeanMs:0,loadMaxMs:0};''')
    s=one(s,'return {active:measurePrr, interrupted:prrInterrupted, requested:prrRequested,',
               '''return {active:measurePrr, interrupted:prrInterrupted, requested:prrRequested,
                trial:prrTrial, held:prrHeld, expired:prrExpired, supply:prrSupply,''')
    s=one(s,'        id: rgbSurface\n','''        id: rgbSurface
        reportPrrState: root.measurePrr
        onPrrState: st => root.samplePrrState(st)
''')
    marker='                    readonly property string want: rgbSurface.frameUrl'
    s=one(s,marker,GATE+marker)
    s=one(s,'                        if (!want) { prrA.source = ""; prrB.source = ""; return; }',
           '''                        if (!want) {
                            safetyRelease.stop();pendingImage=null;
                            prrA.source="";prrB.source="";return;
                        }
                        if (pendingImage) return;''')
    s=one(s,'                        back.source = want;',
           '''                        if (root.measurePrr) loadStarted=Date.now();
                        back.source = want;''')
    s=one(s,'''                            front = img === prrB ? 1 : 0;
                            if (root.measurePrr) {
                                ++root.prrLoaded;
                                root.prrLatest = Number(String(img.source).split("?").pop());
                            }''',
        '''                            if (root.measurePrr) {
                                ++root.prrLoaded;
                                var v=root.prrSupply;
                                var dt=Date.now()-loadStarted;
                                if (v && dt>=0) {
                                    ++v.loadCount;
                                    v.loadMeanMs+=(dt-v.loadMeanMs)/v.loadCount;
                                    v.loadMaxMs=Math.max(v.loadMaxMs,dt);
                                }
                            }
                            if (activeGate && root.prrLatest>root.prrPresented) {
                                pendingImage=img;
                                ++root.prrHeld;
                                safetyRelease.restart();
                                return;
                            }
                            presentImage(img);''')
    marker='                else if (cmd === "gallery")'
    return one(s,marker,'''                else if (cmd.indexOf("playtest")===0) root.runPrrTrial(cmd);
'''+marker)


TRANSFORMS={'main.qml':main,'PrrFrameSurface.qml':surface}
