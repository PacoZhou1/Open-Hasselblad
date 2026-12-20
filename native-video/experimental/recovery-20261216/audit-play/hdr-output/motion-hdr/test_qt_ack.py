"""Original C6 file GET, native serial publisher, asynchronous Qt motion images and PUT.
The ordinary commands and all URL hosts are removed; only private file URLs remain."""
import os,tarfile,hashlib,subprocess,tempfile,json,time
from pathlib import Path
from motion import OUT,C6,HERE,surface,sha
from test_native import build,sites,sequence,SOURCES
os.environ.update(QML_XHR_ALLOW_FILE_READ='1',QML_XHR_ALLOW_FILE_WRITE='1',
    QT_QPA_PLATFORM='offscreen',QML_DISABLE_DISK_CACHE='1',QT_QUICK_BACKEND='software')
from PySide6.QtCore import QEventLoop,QTimer,QUrl,qVersion
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtGui import QGuiApplication

def stage(d):
    with tarfile.open(C6/'x2v-20261216c6-package.tar') as t:
        read=lambda name:t.extractfile(next(f for f in t.getnames()if f.endswith('/'+name))).read().decode()
        adapter=surface(read('PrrFrameSurface.qml'))
        initial=hashlib.sha256(adapter.encode()).hexdigest()
        (d/'FileRequests.js').write_text(read('FileRequests.js'))
    i=adapter.index('    function sendCmd')
    j=adapter.index('    // A serial is published')
    adapter=adapter[:i]+'    function sendCmd(body,done) {throw Error("No command expected");}\n'+adapter[j:]
    i=adapter.index('    function pollState()')
    j=adapter.index('    signal hdrPair')
    adapter=adapter[:i]+'    function pollState() {}\n'+adapter[j:]
    adapter=adapter.replace('http://127.0.0.1:18763','')
    adapter=adapter.replace('/tmp/x2v-play/frame.ppm',str(d/'play/frame.ppm'))
    pair=(HERE.parents[2]/'audit-hdr/stream/motion/MotionPair.qml').read_text()
    for name,src in [('PrrFrameSurface.qml',adapter),('MotionPair.qml',pair)]:
        src=src.replace('file:///tmp/x2v-prr-motion/',(d/'motion').as_uri()+'/')
        src=src.replace('file:///tmp/x2v-prr-hdr/',(d/'still').as_uri()+'/')
        assert 'http:' not in src and 'file:///tmp/' not in src
        (d/name).write_text(src)
    (d/'Probe.qml').write_text('''import QtQuick
Item {
    id:sink
    property var pending:null
    property var front:null
    property bool retired:false
    property string failure:""
    property int seen:0
    property int index:-1
    property bool busy:!!rgb.motionXhr
    function rejectPair(slot,reason){failure=reason}
    function commitPair(slot) {
        var previous=front;
        pending=null;front=slot;seen=slot.packet.serial;index=slot.packet.frameIndex;
        if(previous)previous.retire();
    }
    function retireAll(){if(front)front.retire();front=null;}
    Component {id:pair;MotionPair{}}
    QtObject {id:state;property string phase:"playing";signal commandRequested(var cmd)}
    PrrFrameSurface {
        id:rgb
        session:state;visible:false;motionEnabled:true;activeSession:3;activeRequest:5;
        activeSource:"X2V_PRR_20261216_174240.mov";lastGeneration:1;lastPhase:"playing"
        onHdrPair: function(snapshot) {
            if(!snapshot || pending){sink.failure="bad-state";return;}
            sink.pending=pair.createObject(sink,{sink:sink,producer:rgb,packet:snapshot,accepted:Date.now()})
        }
    }
}
''')
    return initial

def wait(w,match):
    stop=time.monotonic()+1.25
    while True:
        loop=QEventLoop();QTimer.singleShot(2,loop.quit);loop.exec()
        assert not w.property('failure'),w.property('failure')
        if match():return
        assert time.monotonic()<stop,('timeout',w.property('seen'),w.property('index'),w.property('busy'))

def run(d):
    name='174240'
    clip=d/'X2V_PRR_20261216_174240.mov'
    clip.symlink_to(SOURCES/name/'fullspeed.mov');(d/'play').mkdir()
    ack=d/'motion/ack'
    adapter=stage(d)
    engine=QQmlApplicationEngine();engine.load(QUrl.fromLocalFile(str(d/'Probe.qml')))
    window=engine.rootObjects()[0]
    count=0;slots=0
    with subprocess.Popen([d.parent/'probe',clip.name,'qt'],cwd=d,stdin=subprocess.PIPE,stdout=subprocess.PIPE)as p:
        def receipt(n,held):
            return ack.exists() and ack.read_text()==f'M1 {n} {held} 0 0\n' and not window.property('busy')
        def reply():p.stdin.write(b'x');p.stdin.flush()
        try:
            p.stdin.write(sites.tobytes())
            for k,index,raw,params in sequence(name):
                p.stdin.write(params.tobytes());p.stdin.write(memoryview(raw).cast('B'));p.stdin.flush()
                line=p.stdout.readline().decode().split()
                assert line[:3]==['frame',str(k),str(k+1)]
                if k<89:
                    wait(window,lambda:window.property('seen')==k+1 and window.property('index')==k)
                    if k>0:wait(window,lambda:receipt(k+1,k+1))
                    slots=max(slots,len(list((d/'motion').glob('base-*.ppm'))))
                    count+=1
                    if k==88:
                        window.retireAll()
                        wait(window,lambda:receipt(89,0))
                reply()
            assert p.stdout.readline()==b'end 90\n'
            reply()
            assert p.wait(timeout=15)==0
            assert not ack.parent.exists() and not (d/'still').exists()
        finally:
            if p.poll() is None:p.kill()
    assert count==89 and slots==2
    return dict(scope='Local Qt timer GET, asynchronous dual P6 and real queued PUT. Forced due; no FPS.',
        qt=qVersion(),adapter=adapter,arm=sha(OUT/'x2v_prr_play'),clip=name,frames=count,
        verified_receipts=count,peak_live=slots,last_ack='M1 89 0 0 0',clean=True)

if __name__=='__main__':
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory(dir=OUT)as t:
        d=Path(t);build(d,'address,undefined')
        work=d/'qt';work.mkdir()
        result=run(work)
        print(result)
        (OUT/'qt-ack.json').write_text(json.dumps(result,indent=2)+'\n')
