"""QTouchEvent -> packaged Gallery -> Controls -> PlaybackSession commands."""
import json
from PySide6.QtCore import QObject
from PySide6.QtTest import QTest
from touch import finger, view


SCENE = '''import QtQuick
Item {
    width:1024; height:768
    property int seq: 0
    property var sent: []
    PlaybackSession {
        id: s;available:true; fresh:true; catalogReady:true
        clips:[{id:"a",duration:317.2,title:"first",thumbnail:"",source:"a.mov",format:"mov"},
               {id:"b",duration:13,title:"second",thumbnail:"",source:"b.mov",format:"mov"}]
        onCommandRequested: cmd=>sent.push(cmd)
    }
    VideoGallery {id:g;anchors.fill:parent;session:s;onLeaveRequested:g.visible=false}
    function snapshot(phase,position,old) {
        return s.applyPlayerSnapshot({sessionId:s.sessionId-(old?1:0),sequence:++seq,
            phase:phase,position:position,positionKnown:true,duration:s.duration,
            ackRequestId:s.requestId,canSeek:true,canPause:true,canResume:true})
    }
    function dumpCommands(){return JSON.stringify(sent)}
    function open(){g.visible=true;return s.open("a")}
    function half(){return g.handleBodyNav({key:65,isAutoRepeat:false})}
    function fresh(value){s.fresh=value}
    function adjacent(){return s.openAdjacent(1)}
}'''


def run(files,tmp):
    for name in ('Catalog.js','PlaybackSession.qml','VideoGallery.qml','VideoPlaybackControls.qml'):
        (tmp/name).write_text(files[name].replace('import com.hasselblad.keys',''))
    win,r=view(tmp,'ScrubTest.qml',SCENE)
    send=finger(win)
    button=r.findChild(QObject,'videoSeekButton')
    def calls():return json.loads(r.dumpCommands())
    def seek_count():return sum(x['op']=='seek' for x in calls())
    assert r.open()
    assert r.snapshot('paused',13,False)
    QTest.qWait(36)
    def press(x=500):
        send('press',x,728)
        assert button.property('pressed')
    rows=[]
    for i,(x,phase) in enumerate([(316,'paused'),(884,'playing'),(600,'ended'),(4,'paused'),(990,'playing'),
                                 (557,'paused'),(800,'paused'),(636,'playing'),(600,'paused')]):
        assert r.snapshot(phase,10,False)
        count=len(calls())
        press(600 if i==8 else 421)
        if i!=8:
            for pos in [501,477,x]:
                send('move',pos,728)
        assert len(calls())==count
        send('release',x,728)
        cmd=calls()[-1]
        assert len(calls())==count+1 and cmd['op']=='seek'
        wanted=max(0,min(1,(x-316)/(884-316)))*317.2
        assert abs(cmd['seconds']-wanted)<1e-5,(i,cmd,wanted)
        # Another tap during this seek may not issue a second one.
        send('press',600,728);send('release',600,728)
        assert len(calls())==count+1
        rows.append(dict(phase=phase,x=x,seconds=cmd['seconds']))
    assert r.snapshot('paused',10,False)
    before=seek_count()
    for interrupt in ['freshness','switch','half_press']:
        press()
        send('move',701,728)
        if interrupt=='freshness':
            r.fresh(False)
            r.fresh(True)
        if interrupt=='switch':
            assert r.adjacent()
            assert calls()[-1]['op']=='stop'
            assert r.snapshot('idle',0,False)
            QTest.qWait(31)
            assert calls()[-1]['source']=='b.mov'
            assert r.snapshot('paused',2,False)
            assert not r.snapshot('playing',1,True)
        if interrupt=='half_press':
            assert r.half()
            assert calls()[-1]['op']=='stop'
            assert r.snapshot('idle',0,False)
        send('release',800,728)
        assert seek_count()==before,interrupt
    win.close()
    return dict(seeks=rows,interruptions=['lost then restored freshness','switch then stale snapshot','gallery half-press route'],
                commands=[x['op'] for x in calls()])
