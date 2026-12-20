"""Render the real patched overlay and hint using the timeline seam only."""
import os,tempfile,shutil
os.environ.update(QT_QPA_PLATFORM="offscreen",QT_QUICK_BACKEND="software")
from candidate import OUT
from pathlib import Path
from PySide6.QtCore import QUrl,QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

def ui():
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        q=Path(tmp)/'Stage.qml'
        shutil.copy(OUT/'ui/RecordingOverlay.qml',q.parent)
        main=(OUT/'ui/main.qml').read_text()
        def region(a,b):
            i=main.index(a);return main[i:main.index(b,i)]
        q.write_text('''import QtQuick
Rectangle {
    id:root
    width:1300; height:970; color:"#404044"
    property string lastAfContext:"viewfinder"
    property bool pending:false
    property string phase:"idle"
    property int frames:0
    property real seconds:0
    property string profileId:"raw_3920_2946_30"
    property bool settingsOpen:false
    property var pendingRecordAfterExposure:null
    property var bodyKeys:({startCommandPending:pending})
    property var modeTransition:({active:false})
    property var videoGallery:({visible:false})
    property var liveviewLoader:({item:{touchTracking:{identificationBlocksDouble:true}}})
    property var profileSelection:({selected:{format:"PRR",width:3888,height:2912}})
    property var rec:({fresh:true,session:"up",mode:"video",frames:frames,seconds:seconds,phase:phase,detail:"",profileId:profileId})
    function hint(){trackingHint.restart()}
    function tick(){recorder.tick()}
    RecordingOverlay {
        objectName:"overlay"
        id:overlay
        recorder:clockAdapter
        anchors.fill:parent
        hardwareShutterReady:true
    }
    property var clockAdapter:recorder
''' +region('    QtObject {\n        id: recorder','    PlaybackSession {')+
        region('    Timer { id: trackingHint','    // The stock ISO / WB lists')+'\n}\n')
        v=QQuickView();v.setSource(QUrl.fromLocalFile(str(q)))
        v.show();QTest.qWait(70)
        r=v.rootObject();assert r
        o=r.findChild(QObject,'overlay')
        hint=r.findChild(QObject,'trackingDetectionHint')
        def state(ph,n,t,pending,text,red,shot=''):
            for key,val in zip(('pending','phase','frames','seconds'),(pending,ph,n,t)):
                assert r.setProperty(key,val)
            r.tick();QTest.qWait(20)
            assert (o.property('statusText'),o.property('activeBorder'))==(text,red),(ph,n,o.property('statusText'))
            if shot:assert v.grabWindow().copy(0,0,1300,155).save(str(OUT/(shot+'.png')))
        state('idle',0,0,True,'正在启动…',False,'waiting')
        state('starting',350,0,False,'正在启动…',False)
        state('recording',0,0,False,'正在启动…',False)
        state('recording',2,.07,False,'REC  00:00',True,'recording')
        r.hint();state('recording',96,3.2,False,'REC  00:03',True,'detection')
        assert hint.property('visible')
        r.setProperty('settingsOpen',True);QTest.qWait(20)
        assert not hint.property('visible')
        state('error',0,0,False,'录制失败',False)
        state('recording',1,0.04,False,'REC  00:00',True)
        for fps in (24,25,30):
            r.setProperty('profileId','raw_3920_2946_'+str(fps))
            state('recording',fps,4.9,False,'REC  00:00',True)
            state('recording',fps+1,5.1,False,'REC  00:01',True)
            state('recording',fps+1,8.3,False,'REC  00:01',True)
            state('recording',fps*3+1,8.5,False,'REC  00:03',True)
            state('starting',fps*3+1,8.5,False,'正在启动…',False)
            state('recording',1,4.6,False,'REC  00:00',True)
        r.setProperty('profileId','h264_1300_970_24')
        state('recording',24,5.2,False,'REC  00:05',True)
        print('PASS: 7 display states, RAW playhead at 24/25/30, stalled clock, repeat start, H264, hint')
        v.close()
if __name__=='__main__':ui()
