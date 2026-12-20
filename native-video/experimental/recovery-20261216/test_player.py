"""Qt pointer and command contract tests. Only /cmd and status I/O are simulated."""
import os
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software')
from pathlib import Path
import player_ui
from test_switch import STAGE,read
from PySide6.QtCore import Qt,QPoint,QUrl,QObject
from PySide6.QtTest import QTest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
app=QGuiApplication([])
d=STAGE/'player-test'
d.mkdir(exist_ok=True)
for k in ['Catalog.js','FileRequests.js','PlaybackSession.qml','VideoPlaybackControls.qml','PrrFrameSurface.qml']:
    s=read(k)
    if k=='VideoPlaybackControls.qml':s=player_ui.controls(s)
    if k=='PrrFrameSurface.qml':
        s=player_ui.surface(s)
        s=s[:s.index('    function sendCmd(')]+"""
    property var done:null
    property var past:null
    property string sent:""
    property int calls:0
    function sendCmd(body,cb) { sent=body;calls++;past=done;done=cb; }
    function pollState() {}
"""+s[s.index('    // A serial is published'):s.index('    function pollState(')]+s[s.index('    function applyState('):]
    (d/k).write_text(s)
scene="""import QtQuick
Item {
    id:r;width:1024;height:768
    Image {anchors.fill:parent; source:"@base";fillMode:Image.PreserveAspectFit}
    PlaybackSession { id:s;objectName:"session";fresh:true;available:true
        selectedClip:({title:"test",source:"take.mov"}); phase:"paused";sessionId:1;requestId:3 }
    PrrFrameSurface { id:p; objectName:"surface"; session:s;visible:false
        activeSession:1;activeRequest:3;activeSource:"take.mov";localFrames:false }
    VideoPlaybackControls { id:b;objectName:"controls";anchors.fill:parent;player:s
        onTogglePlayback:s.togglePlayback()
        onCloseRequested:s.stop()
        onSeekRequested:seconds=>s.seek(seconds) }
    function snapshot(pos,enabled,phase) {
        p.applyState({source:"take.mov",phase:phase,generation:22,position:pos,duration:10,seekable:enabled})
    }
    function ack(){p.done(200)}
    function late(){p.past(500)}
    function open(){s.catalogReady=true;s.clips=[{id:"new",duration:10,source:"take.mov",title:"new"}];s.open("new")}
}"""
(d/'Test.qml').write_text(scene.replace('@base',(STAGE.parent/'remaining-20261214/comparison/roompair.png').as_uri()))
v=QQuickView()
v.setSource(QUrl.fromLocalFile(str(d/'Test.qml')))
v.show()
QTest.qWait(130)
r=v.rootObject()
assert r,v.errors()
s=r.findChild(QObject,'session');p=r.findChild(QObject,'surface');b=r.findChild(QObject,'controls')
def click(x):QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,QPoint(x,727))
r.snapshot(3,False,'paused');click(600);assert p.property('calls')==0
r.snapshot(3,True,'paused');click(600);assert p.property('sent')=='seek 5000 take.mov\n'
r.ack();r.snapshot(5,True,'paused');assert not s.property('pendingOp')

for i,x in enumerate((700,1001,5)):
    QTest.mousePress(v,Qt.LeftButton,Qt.NoModifier,QPoint(350,728))
    for k in [405,509,650,x]: QTest.mouseMove(v,QPoint(k,729),3)
    QTest.qWait(30)
    assert p.property('calls')==i+1 and b.property('scrubbing')
    if i==0:assert v.grabWindow().save(str(STAGE/'playback-preview.png'))
    QTest.mouseRelease(v,Qt.LeftButton,Qt.NoModifier,QPoint(x,728))
    assert p.property('calls')==i+2 and not b.property('scrubbing')
    target=max(0,min(10000,round((x-316)/568*10000)))
    assert p.property('sent')==f'seek {target} take.mov\n'
    r.ack()
    r.snapshot(target/1000,True,'paused')
    assert not s.property('pendingOp') and s.property('phase')=='paused'
click(61);assert p.property('sent')=='resume\n'
r.ack();r.snapshot(2,True,'playing')
click(600);assert p.property('sent')=='seek 5000 take.mov\n'
click(997);assert p.property('sent')=='stop\n'
r.late();assert s.property('phase')=='stopping'
r.ack();assert s.property('phase')=='idle'
p.setProperty("commandDeadlineMs",50)
r.open();r.late();assert s.property('phase')=='loading'
r.ack();r.snapshot(2,True,'playing')
click(610);QTest.qWait(130)
assert s.property('phase')=='error' and not p.property('posting')
r.ack();assert s.property('phase')=='error'
print('PASS: legacy, middle, drag/edges, resume, close while seeking, stale reply, timeout')
v.close()
