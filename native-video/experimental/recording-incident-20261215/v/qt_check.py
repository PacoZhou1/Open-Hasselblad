"""Replay the packaged QML stop transition using the actual Qt binding engine."""
import tarfile,json,os,sys,tempfile
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtGui import QGuiApplication
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlEngine, QQmlComponent
ROOT=Path(__file__).resolve().parents[4]
def file(pkg,end):
    m=json.loads((pkg/'manifest.json').read_text())
    with tarfile.open(pkg/m['package']) as a:
        f,=[n for n in a if n.name.endswith('/'+end)]
        return a.extractfile(f).read()
def replay(engine,pkg):
    qml=file(pkg,'main.qml').decode()
    ticks=qml[qml.index('        confirmedTicks:'):qml.index('        confirmedFirst:root.firstCount')]
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/'RecordingOverlay.qml').write_bytes(file(pkg,'RecordingOverlay.qml'))
        main='''import QtQuick
Item {
    id: root
    objectName: "test"
    property int clockWritten: 0
    property bool proof: false
    property string badges: ""
    QtObject {
        id:rec
        property string phase: "idle"
        property int frames: 0
        property bool fresh: true
    }
    QtObject {
        id:recorder
        readonly property bool videoMode:true
        readonly property bool fresh:rec.fresh
        property string phase:rec.phase
        property int frames: rec.phase==="recording" ? Math.max(0,rec.frames) : 0
        readonly property int rawRate:30
        readonly property double durationTicks: rec.phase!=="recording" ? 0 : Math.max(0,frames-1)*(90000/rawRate)
        readonly property bool rtpConfirmedOff: rec.phase==="saved" || rec.phase==="idle"
        property bool stopNeedsRetry:false
        property bool waitingForStart:false
        property string previewError:""
    }
    RecordingOverlay {
        id: overlay
        recorder: recorder
        confirmedProgress:root.proof
        onStatusTextChanged: root.badges += statusText + "|"
'''+ticks+'''
    }
    function play() {
        rec.frames=640;rec.phase="recording"
        root.clockWritten=700
        root.proof=true;rec.fresh=false
        if(overlay.uncertain || !overlay.recording) return "red lost"
        root.proof=false
        if(!overlay.uncertain || overlay.recording) return "false red"
        rec.fresh=true
        root.badges=""
        rec.phase="finalizing"
        var delta=root.badges
        rec.phase="saved"
        root.clockWritten=0
        rec.frames=1
        rec.phase="recording"
        return delta+":"+overlay.statusText
    }
}'''
        main=main.replace('id:recorder','id:src').replace('recorder: recorder','recorder: src').replace('recorder.rawRate','src.rawRate')
        p=d/'Host.qml';p.write_text(main)
        comp=QQmlComponent(engine,QUrl.fromLocalFile(str(p)))
        if comp.isError():raise ValueError([x.toString() for x in comp.errors()])
        root=comp.create()
        assert root,comp.errors()
        reply=root.play()
        print(pkg.parent.name,reply)
        return reply
app=QGuiApplication([])
e=QQmlEngine()
j=ROOT/'local-verification/recording-incident-20261215'
a,b,z=[replay(e,j/r/'release') for r in ('u','v','z')]
assert '00:21' in a and '00:21' not in b and b.endswith('00:00') and '正在停止' in b

assert b==z
