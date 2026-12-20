"""Real QML pointer handling, fake transport. No application or camera connections."""
import os,tempfile,shutil
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software')
from PySide6.QtCore import QPoint,QUrl,Qt,QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from make_player import OUT
from pathlib import Path

def run():
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        for f in (OUT/'ui').glob('*'):shutil.copyfile(f,d/f.name)
        f=d/'PrrFrameSurface.qml'
        src=f.read_text()
        a=src.index('    function sendCmd(')
        b=src.index('    function applyState(')
        f.write_text(src[:a]+'''
    property string lastCommand:""
    property int commands:0
    property var previous:null\n    property var complete:null
    function sendCmd(body,done){
        lastCommand=body;commands++
        previous=complete;complete=done
    }
    function pollState(){}
'''+src[b:])
        t=d/'Test.qml'
        t.write_text('''import QtQuick
Item {
 id:host;width:1024;height:768
 PlaybackSession { id:bridge; fresh:true; available:true; selectedClip:({title:"video",source:"clip.mov"})
        phase:"paused"; sessionId:1; requestId:3; objectName:"sess" }
 PrrFrameSurface { id:surface; objectName:"surface";session:bridge; visible:false;activeSession:1;activeRequest:3;activeSource:"clip.mov" }
 VideoPlaybackControls { anchors.fill:parent;player:bridge;onSeekRequested: seconds => bridge.seek(seconds) }
 function snapshot(hasSeek){
    surface.applyState({source:"clip.mov",phase:"paused",generation:12,position:2,duration:10,seekable:hasSeek})
 }
 function late(){surface.complete(200)}
 function stale(){surface.previous(500)}
 function reopen(){
    bridge.catalogReady=true;bridge.clips=[{id:"new",duration:10,source:"clip.mov",title:"new"}]
    bridge.open("new")
 }
 function fail(){surface.complete(500)}
 function stop(){bridge.stop()}
}
''')
        v=QQuickView();v.setSource(QUrl.fromLocalFile(str(t)))
        v.show();QTest.qWait(100)
        obj=v.rootObject();assert obj,v.errors()
        p=obj.findChild(QObject,'surface');s=obj.findChild(QObject,'sess')
        def click(x):QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,QPoint(x,730))
        obj.snapshot(False);click(510);assert p.property('commands')==0
        obj.snapshot(True);click(510)
        assert p.property('lastCommand')=='seek 5000 clip.mov\n'
        assert p.property('waitingForPosition')
        obj.late();obj.snapshot(True)
        assert not p.property('waitingForPosition') and not s.property('pendingOp')
        QTest.mousePress(v,Qt.LeftButton,Qt.NoModifier,QPoint(250,731))
        for x in (301,346,500,700,830):QTest.mouseMove(v,QPoint(x,731))
        assert p.property('commands')==1
        QTest.mouseRelease(v,Qt.LeftButton,Qt.NoModifier,QPoint(830,731))
        assert p.property('commands')==2 and p.property('lastCommand')=='seek 9678 clip.mov\n'
        obj.stop();obj.stale()
        assert s.property('phase')=='stopping'
        obj.late()
        assert s.property('phase')=='idle' and not p.property('activeSource')
        p.setProperty("commandDeadlineMs",50)
        obj.reopen()
        assert s.property('phase')=='loading'
        obj.stale()
        assert s.property('phase')=='loading'
        obj.late();obj.snapshot(True)
        click(520);QTest.qWait(120)
        assert s.property('phase')=='error' and not p.property('posting')
        obj.late()
        assert s.property('phase')=='error' and not s.property('pendingOp')
        obj.stop();obj.late();obj.reopen()
        assert s.property('phase')=='loading'
        obj.stop();obj.stale()
        assert s.property('phase')=='stopping'
        obj.late()
        assert s.property('phase')=='idle'
        print('PASS: legacy, one seek per drag, stale replies, timeout, reopen, stop while loading')
        v.close()
if __name__=='__main__':run()
