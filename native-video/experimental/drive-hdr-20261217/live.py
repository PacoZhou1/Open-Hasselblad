"""Opt-in monitor trial. Keep ordinary gallery and ISP as fallbacks."""
from drive_six import HERE,one
import json,hashlib

def adapt_main(s):
    s=one(s,'    readonly property var x2vPrrSource: rgbSurface',
            (HERE/'live.inc').read_text()+'    readonly property var x2vPrrSource: rgbSurface')
    s=one(s,'    function requestRecordingStart() {','''    function requestRecordingStart() {
        livePairs.close("record");''')
    s=one(s,'    function openGallery() {','''    function openGallery() {
        livePairs.close("gallery");''')
    s=one(s,'    function beginVideoMenu() {','''    function beginVideoMenu() {
        livePairs.close("menu");''')
    s=one(s,'                else if (/^hv(Enable','''                else if (cmd==="hlCheck" || cmd==="hlExit") {
                    if (cmd==="hlCheck") root.uiLog("live_hdr_start",{ok:root.beginHdrStandby()})
                    else livePairs.close("operator");
                }
                else if (/^hv(Enable''')
    s=one(s,'if (!playbackController.active && !videoHdr.fenced && !videoHdr.draining) {',
           'if (!playbackController.active && !videoHdr.fenced && !videoHdr.draining && livePairs.closing && !liveHdr.fenced && !liveHdr.draining && !liveHdr.owned) {')
    return one(s,'prrMeter: root.prrMeter(),','''hdrWatch:{permit:livePairs.permitted,active:livePairs.streaming,shown:liveHdr.showing,
                   lease:livePairs.lease,received:livePairs.received,missed:livePairs.skipped,stale:livePairs.tooLate,
                   release:livePairs.acked,why:livePairs.reason,swaps:liveHdr.view?liveHdr.view.stats():null},
                 prrMeter: root.prrMeter(),''')

def adapt_slot(s):
    # Only a small tmpfs pair, and only if the retained LUT is still valid.
    s=one(s,'    property bool retired: false','''    property bool retainedLoad: false
    property bool retired: false''')
    assert s.count('asynchronous: true; cache: false;')==2
    s=s.replace('asynchronous: true; cache: false;', 'asynchronous: !slot.retainedLoad; cache: false;')
    return one(s,'readonly property string directory: packet.motion===true ?',
         'readonly property string directory: packet.live===true ? producer.directory : packet.motion===true ?')

def adapt_shape(s):
    return one(s,'v.base==="base-"+v.serial+".ppm" && v.gain==="gain-"+v.serial+".ppm";',
        '''(v.live===true ?
            v.motion===true && Number.isInteger(v.slot) && v.slot>=0 && v.slot<3 &&
            Number.isSafeInteger(v.stampMs) && v.stampMs>0 &&
            v.base==="base"+v.slot+".ppm" && v.gain==="gain"+v.slot+".ppm" :
            v.base==="base-"+v.serial+".ppm" && v.gain==="gain-"+v.serial+".ppm");''')

def adapt_surface(s):
    s=one(s,'queue={packet:v,accepted:Date.now()};','queue={packet:v,accepted:v.live===true ? v.stampMs : Date.now()};')
    s=one(s,'Date.now()-q.accepted>180','Date.now()-q.accepted>(q.packet.live===true ? 100 : 180)')
    s=one(s,'v.motion===true && delay>180','v.motion===true && (delay<0 || delay>(v.live===true ? 100 : 180))')
    s=one(s,'Math.max(1,180-delay)','Math.max(1,(v.live===true ? 100 : 180)-delay)')
    s=one(s,'Date.now()-front.accepted>180',
            '(Date.now()<front.accepted || Date.now()-front.accepted>(snap.live===true ? 100 : 180))')
    # A fault does not hide and reshow a valid frame. Normal video timings remain unchanged.
    s=one(s,'gap.interval=900;', 'gap.interval=surface.front.packet.live===true ? 1200 : 900;')
    # One of three bounded, prevalidated in-memory image pairs; an async
    # provider request would otherwise queue behind the new LUT.
    s=one(s,'    readonly property bool ready: tableReady || retaining', '''    readonly property bool ready: tableReady || retaining
    readonly property bool liveBridge: revealed && snap && snap.live===true &&
        retaining && handover.running && !failed && lut.status===Image.Loading &&
        landedHead===Constants.panelHeadRoom && landedUrl!==targetUrl && control.usable
    property int retainedSwaps: 0''')
    s=one(s,'producer:producer,accepted:q.accepted});',
           'producer:producer,accepted:q.accepted,retainedLoad:q.packet.live===true && liveBridge});')
    s=one(s,'if (revealed && !tableReady) return;', 'if (revealed && !tableReady && !liveBridge) return;')
    s=one(s,'if (retired || !visible || !tableReady || !control',
          'if (retired || !visible || (!tableReady && !liveBridge) || !control')
    s=one(s,'if (handover.running || landedUrl!==targetUrl || landedHead!==Constants.panelHeadRoom) {',
          'if (tableReady && (handover.running || landedUrl!==targetUrl || landedHead!==Constants.panelHeadRoom)) {')
    s=one(s,'        presented();\n        confirmTable();',
          '        presented();\n        if (tableReady) confirmTable(); else ++retainedSwaps;')
    return s

def adapt_window(s):
    return one(s,'interval:1400; onTriggered:if (!lane.spent',
        'interval: lane.rgbSurface && lane.rgbSurface.objectName==="x2vLivePairs" ? 1800 : 1400; onTriggered:if (!lane.spent')

TRANSFORMS={'MotionPair.qml':adapt_slot,'C2Surface.qml':adapt_surface,'C2HdrWindow.qml':adapt_window,
           'StreamPair.js':adapt_shape,'main.qml':adapt_main}

def scripts(load):
    return {k:f(load(k).decode()).encode()for k,f in TRANSFORMS.items()}|{
        'LivePairs.qml':(HERE/'LivePairs.qml').read_bytes()}

def integrate(v,files,g,paths):
    sha=lambda b:hashlib.sha256(b).hexdigest()
    # Dry run variants share one UI. Only 24p may replace the non-recording monitor.
    # Name the acquisition policy explicitly. An unrelated UI revision must
    # never change the sample interval. Unknown releases need an explicit choice.
    assert v == '20261217t8', 'monitor policy is explicitly pinned to T8'
    kind = 'fast'
    d=HERE.parents[2]/'local-verification/drive-hdr-20261217/monitor/v3'/kind/'24'
    proof=json.loads((d/'build.json').read_text())
    lib=f'/system/lib64/libx2v_quality24_{v}.so'
    new=(d/'quality24.so').read_bytes()
    assert sha(files[lib])==proof['reference']
    assert proof['fps']==24 and proof['step']==2
    assert proof['library']==sha(new) and proof['source']==sha((d/'resident.c').read_bytes())
    assert proof['library']=='2577e52a4a934875c1b41ee821d77a61e5441dc5d45e07ade23469ab3f8099f4'
    assert proof['monitor_inputs']=={p.name:sha(p.read_bytes()) for p in (HERE/'monitor').glob('*.inc')}
    assert proof['rolloff']==sha((HERE/'rolloff/x2v_rolloff.h').read_bytes())
    assert 'D1 ' in (HERE/'LivePairs.qml').read_text()
    assert b'/tmp/x2v-live/monitor' in new
    files[paths['session']]=one(files[paths['session']],sha(files[lib]).encode(),sha(new).encode())
    files[lib]=new
    layer=scripts(lambda n:files[g+'/'+n])
    assert b'--hdr-motion' in files[paths['player']]
    for k,data in layer.items():
        files[g+'/'+k]=data
    import hdr_entries as ui
    for name,fn in [('VideoGallery.qml',ui.gallery),('ExperimentalVideoSettings.qml',ui.setting),
                    ('ExperimentalVideoUi.qml',ui.ui),('main.qml',lambda s:ui.entry(s,kind=='fast'))]:
        key=g+'/'+name
        files[key]=fn(files[key].decode()).encode()
