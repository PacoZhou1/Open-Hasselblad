"""Offline only: A4 QML from tar, local generated PPMs, no transport."""
import json, os, tarfile, sys, hashlib
import shutil, tempfile
from pathlib import Path
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
import play_audit, exit_guard
from PySide6.QtCore import Qt,QPoint,QUrl,QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtQml import QQmlApplicationEngine
base=Path(__file__).resolve().parents[4]/'local-verification/recovery-20261216'
q=base/'audit-play'/'test';q.mkdir(parents=True,exist_ok=True)
ver=sys.argv[1] if len(sys.argv)>1 else '20261216a4'
patch_play=ver in ('20261216a4','20261216a5')
patch_exit=patch_play or '--guard' in sys.argv
rel=base/ver/'release'
m=json.loads((rel/'manifest.json').read_text())
def read(name):
    k=next(k for k in m['files'] if k.endswith('/'+name))
    with tarfile.open(rel/m['package']) as t:b=t.extractfile('payload'+k).read()
    assert hashlib.sha256(b).hexdigest()==m['files'][k]
    s=b.decode()
    if patch_play and name in play_audit.TRANSFORMS:
        s=play_audit.transform(name,s)
    if patch_exit and name in exit_guard.TRANSFORMS:
        s=exit_guard.TRANSFORMS[name](s)
    return s
main=read('main.qml')
dual='C2HdrWindow {' in main
if dual:
    # Run the same SDR transport tests with the packaged optional HDR bridge
    # present. The process has no camera singleton or rendering privileges.
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'audit-hdr/panel'))
    import test_panel as panel
    resources=tempfile.TemporaryDirectory(dir=base/'audit-play')
    fixture=Path(resources.name)
    panel.prepare(fixture,False)
    lut=fixture/'com/hasselblad/luts'
    lut.mkdir()
    (lut/'qmldir').write_text('module com.hasselblad.luts\nLut 1.0 Lut.qml\n')
    shutil.copyfile(panel.RES/'62/qt/qml/com/hasselblad/luts/Lut.qml',lut/'Lut.qml')
    components=['C2HdrWindow.qml','C2Surface.qml','StreamPair.js']
    if any(k.endswith('/MotionPair.qml') for k in m['files']):components.append('MotionPair.qml')
    for k in components:
        (fixture/k).write_text(read(k))
for k in ('VideoPlaybackControls.qml','PlaybackSession.qml','Catalog.js','VideoGallery.qml','PrrFrameSurface.qml'):
    s=read(k).replace('import com.hasselblad.keys','')
    if k=='PrrFrameSurface.qml':
        s=s[:s.index('    function sendCmd(')]+'''
    property var done:null
    property var past:null
    property string sent:""
    property int calls:0
    function sendCmd(body,cb) { sent=body.trim();calls++;past=done;done=cb }
'''+s[s.index('    // A serial is published'):]
        s=s.replace('http://127.0.0.1:18763','file:///no-transport')
    (q/k).write_text(s)
(q/'FileRequests.js').write_text('.pragma library\nfunction read(key,url,done) {return false;}\n')
for f in range(4):
    (q/f'bank{f}.ppm').write_bytes(b'P6\n16 16\n255\n'+bytes([f*60,40,70])*256)
scene='''import QtQuick
Window {
    id: root; width:1024; height:768; visible:true
    property double telemetryUntil: Date.now()+30000
    PlaybackSession {id:playbackController; objectName:"session"; available:true;fresh:true}
    function open() {
        videoGallery.visible=true
        playbackController.catalogReady=true
        playbackController.clips=[{id:"clip",title:"test",duration:10,source:"take.mov",thumbnail:"",format:"mov"}]
        playbackController.open("clip")
    }
    function ack(){rgbSurface.done(200)}
    function late(){rgbSurface.past(500)}
    function snap(phase,pos,g) {
        rgbSurface.applyState({source:"take.mov",phase:phase,generation:g,position:pos,duration:10,seekable:true})
    }
    function leave(){playbackController.stop();videoGallery.visible=false}
    function hideGallery(){videoGallery.visible=false}
    function meterJson(){return JSON.stringify(prrMeter())}
'''+main[main.index('    // Diagnostic lease at clip'):main.index('                // H.264 clips:')]+'''
            }
        }
        onLeaveRequested:root.leave()
    }
}'''
scene=scene.replace('visible: false\n        session: playbackController\n        playbackSurface:', 'visible: true\n        session: playbackController\n        playbackSurface:')
scene=scene.replace('playerBase: "http://127.0.0.1:18763"','frameFile: "'+str(q/'frame.ppm')+'"')
assert 'http:' not in scene
if dual:
    # The allowed expression depends on the original camera's singleton
    # and shutter state. No HDR delivery is sent in these transport cases.
    scene=scene.replace('mainContent: mainContentLoader.item','mainContent: null')
    a=scene.index('        allowed:',scene.index('C2HdrWindow {'))
    b=scene.index('\n    }',a)
    scene=scene[:a]+'        allowed: false'+scene[b:]
    scene='import "'+fixture.as_uri()+'"\n'+scene
    if 'HdrStock.' in scene:
        line='import com.hasselblad.constants as HdrStock'
        assert line in main
        scene=line+'\n'+scene
(q/'Test.qml').write_text(scene)
app=QGuiApplication([])
engine=QQmlApplicationEngine()
if dual:engine.addImportPath(str(fixture))
engine.load(QUrl.fromLocalFile(str(q/'Test.qml')))
w=engine.rootObjects()[0]
s=w.findChild(QObject,'session')
p=w.findChild(QObject,'x2vPrrFrameSurface')
def click(x):QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,QPoint(x,728))
def phase():return s.property('phase')
def sent():return p.property('sent')
def meter():return json.loads(w.meterJson())
def wait(ms):QTest.qWait(ms)
wait(50);w.open();assert sent()=='open take.mov'
w.ack()
for n in range(1,7):
    w.snap('playing' if n<6 else 'ended',n*10/6,n)
    for _ in range(50):
        wait(10)
        if w.property('prrPresented')==n:break
data=meter()
counts={k:data[k] for k in ('requested','loaded','swaps','errors')}
print('Qt callbacks (synthetic, NOT camera FPS):',counts)
assert data['requested']==data['loaded']==data['swaps']==6 and data['fps']>0 and data['errors']==0
assert phase()=='ended'
click(64);assert sent()=='stop' and phase()=='stopping'
w.ack();wait(20);assert sent()=='open take.mov' and phase()=='loading'
w.ack();w.snap('playing',0,7);wait(40)
assert meter()['swaps']==1
click(64);assert sent()=='pause';w.ack();w.snap('paused',1,7)
for i,x in enumerate([1001,5,600]):
    calls=p.property('calls')
    QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,QPoint(400,728))
    QTest.mouseMove(w,QPoint(x,728),5)
    assert p.property('calls')==calls
    QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,QPoint(x,728))
    pos=[10000,0,5000][i]
    assert sent()==f'seek {pos} take.mov'
    w.ack();w.snap('paused',min(9.966,pos/1000),8+i)
assert meter()['interrupted'] and meter()['fps'] is None
click(600);click(955);assert sent()=='stop';w.late();assert phase()=='stopping'
w.ack();assert phase()=='idle'
p.setProperty('commandDeadlineMs',100)
w.open();w.ack();w.snap('playing',1,11);wait(170)
assert phase()=='error' and '中断' in s.property('error')
click(955);w.ack();assert phase()=='idle'
w.open();w.ack();w.snap('paused',1,12)
for _ in range(4):wait(40);w.snap('paused',1,12)
assert phase()=='paused'
w.snap('playing',1,12)
for _ in range(5):
    wait(40)
    if phase()=='playing':w.snap('playing',1,12)
assert phase()=='error'
click(955);w.ack()
w.open();w.ack();w.snap('ended',10,13)
click(64);w.leave();w.ack();wait(30)
assert phase()=='idle' and sent()=='stop'
for i in [0,1]:
    w.open();w.ack();w.snap('ended',10,14+i);wait(20)
    click(64);assert phase()=='stopping'
    w.ack();assert phase()=='idle'
    if i:w.hideGallery()
    else:w.leave()
    wait(30)
    assert phase()=='idle' and sent()=='stop',('delayed reopen after exit',i,phase(),sent())
print('PASS: PPM swaps, repeat, pauses, head/tail/middle seeks, close/late callback, stalled and lost player, leave during replay')
(q.parent/(ver+('-patched' if patch_exit else '-package')+'.json')).write_text(json.dumps({
    'scope':'Qt offscreen; local generated PPM, simulated transport, no device timing',
    'base':ver,'package_sha256':m['sha256'],'patch_play':patch_play,'patch_exit':patch_exit,
    'counts':counts,'checks_passed':['natural end and replay','pause','seek to tail/head/middle',
    'seek interrupted by exit','late response','missing state','advancing clock with frozen generation',
    'paused state with unchanged generation','exit before stop ack','exit immediately after stop ack',
    'hidden gallery immediately after stop ack']},indent=2)+'\n')
w.close()
