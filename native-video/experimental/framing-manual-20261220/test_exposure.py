"""Run the actual QML exposure timer and first-shutter gate with delayed OEM replies."""
import os
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QML_DISABLE_DISK_CACHE='1')
from pathlib import Path
import json
import tempfile
import tarfile
from PySide6.QtCore import QUrl, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from build import OUT


def between(text, begin, end):
    start = text.index(begin)
    return text[start:text.index(end,start)]


def fixture(d):
    meta = json.loads((OUT/'manifest.json').read_text())
    with tarfile.open(OUT/meta['package']) as f:
        def read(name):
            item, = (p for p in f if p.name.endswith('/'+name))
            return f.extractfile(item).read().decode()
        for file in ('ModeTransitionGate.js','ExposureModeChange.js','VideoExposureVisit.qml'):
            (d/file).write_text(read(file))
        vm = read('X2VLiveviewViewModel.qml')
        main = read('main.qml')
    mod = d/'com/hasselblad/types'
    mod.mkdir(parents=True)
    (mod/'qmldir').write_text('module com.hasselblad.types\nsingleton HblmTypes 1.0 HblmTypes.qml\n')
    (mod/'HblmTypes.qml').write_text('''pragma Singleton
import QtQuick
QtObject {
    enum Values { E_ExpMode_Manual=0, E_ExpMode_AperturePriority=1, E_ExpMode_ShutterSpeedPriority=2,
                  E_ExpMode_ProgramNormal=3, E_SettingsMode_FullAuto=5, E_SettingsMode_Max=255 }
}
''')
    methods = between(vm,'    property bool videoAfNavigation:','    readonly property bool videoFocusSession:')
    assert 'readonly property int videoCurrentSv: Camera.sv_current' in methods
    methods = methods.replace('Camera.sv_current','root.currentSv')
    methods = methods.replace('Camera.exp_mode = value','root.sendMode(value)')
    methods = methods.replace('System.settings_mode = value','root.sendSettings(value)')
    methods = methods.replace('CameraUI.cycleExpMode()','root.sendMode((root.expMode+1)%4)')
    (d/'Live.qml').write_text('''import QtQuick
import "ExposureModeChange.js" as ExposureModeChange
Item {
    id: root
    property int settingsMode: 1
    property int expMode: 1
    property int expModeList: 15
    property int settingsModeList: 63
    readonly property bool isFullAuto: settingsMode === 5
    property bool inSession: false
    property bool exposing: false
    property int lastMode: -1
    property int lastSettings: -1
    property int writes: 0
    // Native codes (12 units per stop), from the archived 013949 stock readback.
    property list<int> svList: [32766,24,36,48,60,72,84,96,108,120,132]
    property int svSelected: 48
    property int currentSv: 48
    property bool isAutoIso: svSelected === 32766
    property int lastSv: -1
    property int isoWrites: 0
    function setSvSelected(sv) {lastSv=sv; isoWrites++}
    function setList(values) {svList=JSON.parse(values)}
    function closeSelectorOverlays() {}
    function sendMode(v) { lastMode = v; writes++ }
    function sendSettings(v) { lastSettings = v; writes++ }
''' + methods + '}\n')
    gate = between(main,'    property int recordIntentEpoch:', '    function writeCmd(')
    observe = between(main,'    function observeExposureVisit(v)', '    VideoFrameGuide {')
    assert main.index('modeTransition.observe(v);') < main.index('root.observeExposureVisit(v);')
    connections = between(main,'        function onVideoExposureChangeFinished(result)', '    }\n    function desiredAfContext()')
    context = between(main, '    function desiredAfContext()', '    function writeAfContext()')
    harness = '''import QtQuick
import "ModeTransitionGate.js" as ModeTransitionGate
Item {
    id: root
    width: 120; height: 120
    property bool isUsbQuestion: false
    property bool settingsOpen: false
    property int publishedSourcePid: 0
    property int starts: 0
    property bool allowPref: true
    property bool manual: true
    property string profile: "raw_3920_2946_30"
    property var pendingRecordAfterExposure: null
    property alias status: exposureVisit.event
    property alias transition: modeTransition.active
    property alias exiting: modeTransition.targetMode
    property bool haveShutter: true
    property string lastSeen: ""
    property bool modal: false
    property bool videoMenuPending: false
    property bool votRecoveryHold: false
    property double afNavigationUntil: 0
    function stockState() { return "liveview" }
    QtObject { id: drive; property bool driveVisible: false }
    function currentContext() {return desiredAfContext()}
    property string reported: "photo"
    readonly property bool timeoutHint: manualEntryHint.running
    QtObject {
        id: videoPrefs
        property bool manualOnEntry: root.manual
        property bool ready: root.allowPref
        property bool saving: false
    }
    QtObject {
        id: modeTransition
        property bool active: false
        property string targetMode: "video"
    }
    QtObject {
        id: rec
        property string session: root.reported === "video" ? "up" : "down"
        property bool usbHold: false
        property bool fresh: true
        property bool backendReady: false
        property string phase: "idle"
        property string profileId: root.profile
    }
    QtObject { id: recorder; property bool videoMode: root.reported === "video" }
    QtObject { id: videoGallery; property bool visible: root.modal }
    QtObject { id: profileSelection; property string selectedProfileId: root.profile }
    QtObject { id: bodyKeys; function cancelPendingStart() {} }
    Item {
        id: liveviewLoader
        property Item item: Item {
            property Item viewModel: Live {
                objectName:"testVM"
                videoAfNavigation: recorder.videoMode && root.haveShutter && root.publishedSourcePid>0
            }
        }
    }
    function writeCmd(s) {
        if (s==="start") starts++
    }
    property int faults: 0
    function uiLog(event,info) { if(event==="exposure_visit_error") faults++ }
    function lostProxy() {
        observeExposureVisit({schema:1, fresh:true, get mode(){throw new Error("unavailable")}})
    }
    function remembered() { exposureVisit.remember() }
    function userMode(mode) {liveviewLoader.item.viewModel.setExpMode(mode)}
    function feedState(encoded) {
        var v=JSON.parse(encoded)
        rec.fresh = v.fresh
        rec.backendReady = v.backend_ready
        publishedSourcePid = v.source_pid
        reported = v.mode
        rec.phase = v.phase
        rec.usbHold = v.usb_hold
        root.observeExposureVisit(v)
    }
    Connections {
        target:liveviewLoader.item.viewModel
''' + connections + '\n    }\n' + observe + gate + context + '\n}\n'
    (d/'Test.qml').write_text(harness)


def run(d):
    fixture(d)
    view = QQuickView()
    view.engine().addImportPath(str(d))
    photo = dict(schema=1,mode='photo',session='down',backend_ready=False,source_pid=0,
                 job_kind='',phase='idle',photo_ready=True,fresh=True,usb_hold=False)
    ready = dict(photo,mode='video',session='up',source_pid=301,backend_ready=True,
                 photo_ready=False,raw_total=30)
    entering = dict(ready,session='entering',job_kind='enter',phase='entering',raw_total=0)
    def start(mode=1, auto=True, initial=True, sv=48, current=None):
        nonlocal root, vm
        view.setSource(QUrl())
        view.setSource(QUrl.fromLocalFile(str(d/'Test.qml')))
        assert view.rootObject(),[e.toString() for e in view.errors()]
        root=view.rootObject()
        vm=root.findChild(QObject,'testVM')
        assert vm
        change(root,manual=auto)
        change(vm,expMode=mode,svSelected=sv,currentSv=sv if current is None else current)
        if initial: update(photo)
    def change(obj,**kv):
        for k,v in kv.items():assert obj.setProperty(k,v),k
    def update(state,**kv):
        root.feedState(json.dumps(dict(state,**kv)))
    def finish():
        QTest.qWait(110)
    def enter():
        root.remembered()
        update(entering)
        assert vm.property('writes')==0
        update(ready)
    def ack():
        change(vm,expMode=0)
        finish()
    root=vm=None
    for mode, fps in [(1,24),(2,25),(3,30),(1,50)]:
        start(mode)
        change(root, profile='raw_3920_2946_'+str(fps))
        enter()
        assert root.requestRecordingStart()
        finish()
        assert vm.property('writes')==1 and vm.property('lastMode')==0
        assert root.property('starts')==0
        ack()
        assert root.property('status')=='manual_confirmed'
        assert root.property('starts')==1
        update(ready,phase='recording')
        update(ready,phase='saved')
        update(photo,job_kind='exit',photo_ready=False,phase='exiting')
        assert vm.property('writes')==1
        update(photo)
        assert vm.property('lastMode')==mode and vm.property('writes')==2
        assert root.property('status')=='photo_requested'
        change(vm,expMode=mode)
        update(photo)
        assert root.property('status')=='photo_confirmed'
        assert vm.property('writes')==2
    print('PASS: M entry, first shutter waits for ack, one start and one photo return for A/S/P, 24/25/30/50')
    # Full-press ownership is read on a separate asynchronous cadence. An edge
    # between that read and the next state poll cannot start using the old A.
    start()
    change(root,haveShutter=False)
    enter()
    finish()
    assert not vm.property('writes')
    assert root.currentContext()=='navigation'
    change(root,haveShutter=True)
    assert root.requestRecordingStart()
    assert root.property('starts')==0, "early shutter overtook manual entry"
    update(ready)
    finish()
    assert vm.property('lastMode')==0
    ack()
    assert root.property('starts')==1
    assert root.currentContext()=='viewfinder'
    print("PASS: late shutter ownership cannot overtake entry; AF returns to viewfinder")
    start()
    root.lostProxy()
    assert root.property('faults')==1
    update(photo)
    enter()
    finish()
    assert vm.property('writes')==1

    # Under AF the OEM controller initially holds exposure. No blind write allowed.
    start()
    change(vm,inSession=True)
    enter()
    assert root.requestRecordingStart()
    finish()
    assert vm.property('writes')==0 and root.property('starts')==0
    change(vm,inSession=False)
    finish()
    ack()
    assert root.property('starts')==1 and root.property('status')=='manual_confirmed'
    # Deliberate A selection in video survives UI visits, a new source and 50p.
    root.userMode(1)
    finish()
    change(vm,expMode=1)
    finish()
    change(root,modal=True)
    update(ready)
    change(root,modal=False)
    update(ready,session='down',source_pid=0,backend_ready=False,job_kind='exit',phase='entering')
    change(root,profile='raw_3920_2946_50')
    update(ready,source_pid=700)
    finish()
    assert vm.property('writes')==2 and vm.property('lastMode')==1
    update(photo)
    assert vm.property('writes')==2

    # A photo taken during a return must never receive a delayed mode change.
    start()
    enter()
    finish()
    ack()
    change(vm,exposing=True)
    update(photo)
    change(vm,exposing=False)
    update(photo)
    assert vm.property('writes')==1

    # Delayed read and start: entry is held while controls are not ready.
    start()
    change(root,allowPref=False)
    enter()
    finish()
    assert not vm.property('writes')
    change(root,allowPref=True)
    update(ready)
    finish()
    assert vm.property('writes')==1
    ack()
    update(photo)
    assert vm.property('lastMode')==1
    for action in ['exit','replace','timeout','usb','cancel']:
        start()
        change(vm,inSession=True)
        enter()
        assert root.requestRecordingStart()
        if action=='exit':
            change(root,transition=True,exiting='photo')
        elif action=='replace':
            update(ready,source_pid=808)
        elif action=='timeout':
            QTest.qWait(2670)
            assert root.property('timeoutHint')
        elif action=='usb':
            update(ready,usb_hold=True)
        elif action=='cancel':
            root.cancelPendingExposureRecord('user')
        change(vm,inSession=False)
        finish()
        ack()
        assert not root.property('starts'),action
        assert vm.property('writes')==(1 if action=='cancel' else 0),action
    print("PASS: AF delay, overwritten source, exposure timeout, stop/exit, USB, menu return, reprofile")
    # Already M, cold start, GUI relaunch and a disabled preference.
    start(0)
    enter()
    finish()
    assert vm.property('writes')==0 and root.property('status')=='already_manual'
    for enabled in [True,False]:
        start(auto=enabled,initial=False)
        update(ready)
        finish()
        assert vm.property('writes')==0
    start(auto=False)
    enter()
    change(root,manual=True)
    update(ready)
    finish()
    assert not vm.property('writes')
    start(initial=False)
    update(entering,boot_pending=1)
    update(ready)
    finish()
    ack()
    update(photo)
    assert vm.property('writes')==1 and vm.property('lastMode')==0

    # Native Full Auto selection is distinct from P even if expMode reads 3.
    start(3)
    change(vm,settingsMode=5)
    enter()
    finish()
    assert root.requestRecordingStart()
    ack()
    assert root.property('starts')==0
    change(vm,settingsMode=1)
    finish()
    assert root.property('starts')==1
    update(photo)
    assert vm.property('lastSettings')==5
    change(vm,settingsMode=5)
    update(photo)
    assert root.property('status')=='photo_confirmed'

    for patch in [dict(fresh=False),dict(phase='recording'),dict(phase='starting'),
                  dict(usb_hold=True),dict(job_kind='exit'),dict(raw_total=0)]:
        start()
        update(entering)
        update(ready,**patch)
        finish()
        assert vm.property('writes')==0
    print('PASS: passthrough, manual, cold video, running session reattach, full auto, stale/recording guards')
    auto_sv=32766
    # Metering can land between stops. Sample after M is reported, then
    # freeze the choice even if automatic metering shifts during the write.
    for mode,rate,metered,target in [(1,24,130,132),(2,25,73,72),(3,30,90,84),(0,50,60,60)]:
        start(mode,sv=auto_sv,current=132 if mode else metered)
        change(root,profile='raw_3920_2946_'+str(rate))
        enter()
        assert root.requestRecordingStart()
        finish()
        assert vm.property('writes')==int(mode!=0)
        if mode:
            assert vm.property('isoWrites')==0
            change(vm,currentSv=metered)
            ack()
        assert vm.property('isoWrites')==1 and vm.property('lastSv')==target
        assert root.property('starts')==0 and root.currentContext()=='navigation'
        change(vm,currentSv=36)
        finish()
        change(vm,svSelected=target)
        finish()
        assert vm.property('isoWrites')==1 and not root.property('starts')
        change(vm,currentSv=target)
        finish()
        assert root.property('starts')==1 and root.currentContext()=='viewfinder'
        assert root.property('status')=='manual_confirmed'
        update(ready,phase='recording')
        # Video ISO changes remain manual and do not alter the stored photo selection.
        change(vm,svSelected=96,currentSv=96)
        update(ready,phase='saved')
        assert vm.property('isoWrites')==1
        update(photo)
        if mode:
            assert vm.property('lastMode')==mode and vm.property('isoWrites')==1
            change(vm,expMode=mode)
            update(photo)
        assert vm.property('lastSv')==auto_sv and vm.property('isoWrites')==2
        change(vm,svSelected=auto_sv,currentSv=55)
        update(photo)
        assert root.property('status')=='photo_confirmed'
    print('PASS: Auto ISO -> nearest manual stop -> Auto; M/A/S/P and four frame rates')
    # An explicit original ISO wins over the meter; avoid even a redundant write.
    start(1,sv=72,current=71)
    enter()
    finish()
    change(vm,currentSv=72)
    ack()
    assert vm.property('isoWrites')==0
    change(vm,svSelected=108,currentSv=108)
    update(ready)
    update(photo)
    assert vm.property('lastMode')==1 and not vm.property('isoWrites')
    change(vm,expMode=1)
    update(photo)
    assert vm.property('lastSv')==72 and vm.property('isoWrites')==1
    change(vm,svSelected=72,currentSv=72)
    update(photo)
    assert root.property('status')=='photo_confirmed'
    # An OEM handback which already restored both choices needs no host write.
    start(0,sv=60)
    enter()
    change(vm,svSelected=84,currentSv=84)
    update(ready)
    change(vm,svSelected=60,currentSv=60)
    update(photo)
    assert root.property('status')=='photo_unchanged' and vm.property('isoWrites')==0
    # A mode change can also alter the selection. Restore the exact manual value.
    start(2,sv=60)
    enter()
    finish()
    change(vm,svSelected=auto_sv,currentSv=84)
    ack()
    assert vm.property('lastSv')==60
    change(vm,svSelected=60,currentSv=60)
    finish()
    assert root.property('status')=='manual_confirmed'
    update(photo)
    change(vm,expMode=2)
    update(photo)
    assert vm.property('isoWrites')==1 and root.property('status')=='photo_confirmed'
    # If the switch is off there is no ISO ownership, even when already in M.
    start(0,auto=False,sv=auto_sv,current=48)
    enter()
    finish()
    update(photo)
    assert not vm.property('isoWrites') and not vm.property('writes')
    print('PASS: preserve manual Sv and restore edited video ISO; no writes when disabled')
    # No valid metering sample or no manual list must not accidentally select
    # Auto itself or jump to minimum/maximum ISO.
    start(0,sv=auto_sv,current=auto_sv)
    enter()
    assert root.requestRecordingStart()
    finish()
    assert not vm.property('isoWrites') and not root.property('starts')
    vm.setList(json.dumps([32766,32767]))
    change(vm,currentSv=66)
    finish()
    assert not vm.property('isoWrites')
    vm.setList(json.dumps([auto_sv,72,60,36]))
    finish()
    assert vm.property('lastSv')==60 and vm.property('isoWrites')==1
    change(vm,svSelected=60,currentSv=60,isAutoIso=True)
    finish()
    assert not root.property('starts')
    change(vm,isAutoIso=False)
    finish()
    assert root.property('starts')==1
    # M has acknowledged, but the asynchronous ISO write never comes back.
    # A late readback must not resurrect the failed shutter action.
    start(1,sv=auto_sv,current=59)
    enter()
    assert root.requestRecordingStart()
    finish()
    ack()
    assert vm.property('lastSv')==60 and not root.property('starts')
    QTest.qWait(2580)
    assert root.property('timeoutHint')
    change(vm,svSelected=60,currentSv=60)
    finish()
    assert not root.property('starts') and vm.property('isoWrites')==1
    update(photo)
    change(vm,expMode=1)
    update(photo)
    assert vm.property('lastSv')==auto_sv
    # Returning through the mode selector cannot overwrite a new choice.
    start(1,sv=72)
    enter()
    finish()
    ack()
    change(vm,currentSv=96,svSelected=96)
    update(photo)
    change(vm,expMode=1,currentSv=60,svSelected=60)
    update(photo)
    assert root.property('status')=='photo_iso_changed' and not vm.property('isoWrites')
    print('PASS: incomplete Sv / unordered list, delayed Auto flag, missing ISO ack, photographer override')
    view.setSource(QUrl())


if __name__=='__main__':
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
