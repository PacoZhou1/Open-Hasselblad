"""Qt local benchmark. All transport replaced by offline A7 snapshots."""
import hashlib, json, os, sys, tarfile, time
from pathlib import Path
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
from PySide6.QtCore import QUrl,QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtQml import QQmlApplicationEngine
import swap_trial
base=Path(__file__).resolve().parents[4]/'local-verification/recovery-20261216'
q=base/'audit-play'/'swap';q.mkdir(parents=True,exist_ok=True)
ver=sys.argv[1] if len(sys.argv)>1 else '20261216a7'
rel=base/ver/'release'
m=json.loads((rel/'manifest.json').read_text())
with tarfile.open(rel/m['package']) as t:
    for k in ('main.qml','PlaybackSession.qml','PrrFrameSurface.qml','VideoGallery.qml','VideoPlaybackControls.qml','Catalog.js'):
        p=next(p for p in m['files'] if p.endswith('/'+k))
        b=t.extractfile('payload'+p).read()
        assert hashlib.sha256(b).hexdigest()==m['files'][p]
        s=b.decode().replace('import com.hasselblad.keys','')
        if k in swap_trial.TRANSFORMS and 'reportPrrState' not in s:
            s=swap_trial.TRANSFORMS[k](s)
        if k=='main.qml':
            main=s
            continue
        if k=='PrrFrameSurface.qml':
            s=s[:s.index('    function sendCmd(')]+'''
    function sendCmd(body,cb) {cb(200)}
'''+s[s.index('    // A serial is published'):]
            s=s.replace('http://127.0.0.1:18763','file:///no-transport')
        (q/k).write_text(s)
(q/'FileRequests.js').write_text('.pragma library\nfunction read(key,url,done) {return false;}\n')
for f in range(4):
    (q/f'bank{f}.ppm').write_bytes(b'P6\n972 728\n255\n'+bytes([f*60,40,70])*(972*728))
scene='''import QtQuick
Window {
    id:root;width:1024;height:768;visible:true
    property double telemetryUntil:Date.now()+30000
    property bool settingsOpen:false
    property string currentObservation:""
    property string lastGuiCmd:"diag30:playtest1-1-0"
    property bool blockCallbacks:false
    property int frameCount:24
    QtObject { id:rec;property bool fresh:true;property bool busy:false;property bool usbHold:false }
    Timer { id:shotDelay;running:false;interval:900 }
    PlaybackSession {id:playbackController;objectName:"session";fresh:true;available:true}
    function start(mode,index) {
        playbackController.catalogReady=true;
        playbackController.clips=[{id:"clip",title:"test",duration:10,source:"take.mov",thumbnail:"",format:"mov"},
                                  {id:"mp4",title:"other",duration:10,source:"file.mp4",thumbnail:"",format:"mp4"}];
        return runPrrTrial("playtest1-"+mode+"-"+index);
    }
    function standard() {
        videoGallery.visible=true;
        return playbackController.open("clip");
    }
    function snap(g,end) {
        rgbSurface.applyState({source:"take.mov",phase:end?"ended":"playing",generation:g,position:g/30,
           count:frameCount,index:g-1,duration:frameCount/30,seekable:true,frame_ms:[1,2,3,4,5],
           width:972,height:728,fps:30,playback_skipped:0,elapsed_ms:g*1000/30})
    }
    function leave(){playbackController.stop();videoGallery.visible=false}
    function pause(){playbackController.togglePlayback()}
    function stats(){return JSON.stringify(prrMeter())}
'''+main[main.index('    // Diagnostic lease at clip'):main.index('                // H.264 clips:')]+'''
            }
        }
        onLeaveRequested:root.leave()
    }
}'''
scene=scene.replace('enabled: root.measurePrr && videoGallery.visible','enabled: root.measurePrr && videoGallery.visible && !root.blockCallbacks')
scene=scene.replace('playerBase: "http://127.0.0.1:18763"','frameFile: "'+str(q/'frame.ppm')+'"')
assert 'http:' not in scene
(q/'Stage.qml').write_text(scene)
app=QGuiApplication([])
eng=QQmlApplicationEngine()
eng.load(QUrl.fromLocalFile(str(q/'Stage.qml')))
w=eng.rootObjects()[0]
session=w.findChild(QObject,'session')
def stats():return json.loads(w.stats())
def wait(ms):QTest.qWait(ms)
wait(90)
assert not w.start(1,5) and not w.start(1,1)
w.setProperty('lastGuiCmd','playtest1-1-0')
assert not w.start(1,0)
w.setProperty('lastGuiCmd','diag30:playtest1-1-0')
assert w.standard();w.snap(1,False);wait(200)
assert stats()['trial']==-1 and stats()['swaps']==1
w.leave();wait(30)
for action in ('timeout','exit','pause'):
    w.setProperty('blockCallbacks',True)
    assert w.start(1,0)
    w.snap(1,False);wait(20);w.snap(2,False)
    for _ in range(50):
        wait(1)
        if stats()['held']:break
    assert stats()['held']==1,stats()
    if action=='timeout':
        wait(100)
        assert stats()['expired']==1 and w.property('prrLatest')==2
    if action=='pause':
        w.pause();wait(60)
        assert stats()['interrupted'] and stats()['expired']==0
    w.leave();wait(60)
    assert session.property('phase')=='idle' and stats()['expired']==int(action=='timeout')
    w.setProperty('blockCallbacks',False)
print('PASS: lease, invalid/MP4 selection, standard path, fallback, closing or pausing while pending',flush=True)
rows=[]
for pattern,mode in [('steady',0),('steady',1),('pair',0),('pair',1),('pair',1),('pair',0)]:
    assert w.start(mode,0)
    t0=time.monotonic()
    for i in range(24):
        due=i/30 if pattern=='steady' else (i//2)*2/30+(i%2)*.005
        while time.monotonic()-t0<due:wait(1)
        w.snap(i+1,i==23)
    wait(100)
    d=stats()
    assert d['supply']['meanMs']==[1,2,3,4,5] and d['supply']['published']==24
    assert d['requested']==24 and 0<d['swaps']<=d['loaded']<=24
    assert d['trial']==mode and d['errors']==0 and d['last']==24 and not d['interrupted']
    if mode==0:assert d['held']==d['expired']==0
    row=dict(pattern=pattern,**{k:d[k] for k in ('trial','requested','loaded','swaps','held','expired','maxGapMs')})
    rows.append(row)
    print(row,flush=True)
    w.leave();wait(40)
w.close()
result=dict(base=ver,scope='Host offscreen only; synthetic 24 full-size PPM updates at 30/s or pairs 5ms apart. Not a camera FPS result.',rows=rows)
(q/'result.json').write_text(json.dumps(result,indent=2)+'\n')
