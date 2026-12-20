"""Compile a pinned C6 payload and exercise the ongoing display lease in offscreen Qt."""
import json,sys,hashlib,tempfile,tarfile,subprocess,time,shutil
from pathlib import Path
import motion_window as mw
HERE=mw.HERE
sys.path.insert(0,str(HERE.parent))
from test_c3 import base,QGuiApplication,qt,EVENTS,WARNINGS,message,OUT as STREAM
from PySide6.QtCore import QEventLoop,QTimer
from test_refresh import Delayed
OUT=STREAM/'motion'
C6=STREAM.parents[1]/'20261216c6/release'
REAL=STREAM.parents[1]/'audit-play/hdr-output/motion-hdr/pairs-final'

def step(ms):
    # Let the image worker enter Python when the synthetic LUT callback runs.
    loop=QEventLoop()
    QTimer.singleShot(ms,loop.quit)
    loop.exec()

def wait(predicate,ms=1500):
    end=time.monotonic()+ms/1000
    while not predicate() and time.monotonic()<end:
        step(7)
    assert predicate(),EVENTS[-2:]


def log(kind,ctx,text):
    if text.startswith(('X2V_HDR_REFRESH ','X2V_HDR_MOTION ')):
        EVENTS.append(dict(json.loads(text.partition(' ')[2]),topic=text.split()[0]))
    elif 'WindowDoesNotAcceptFocus' in text or text.startswith(('source: Photo','Loaded Photo')):
        pass
    else:
        message(kind,ctx,text.replace('X2V_C4_','X2V_C3_'))


def sources():
    manifest=json.loads((C6/'manifest.json').read_text())
    checks={p.strip():h for h,p in (l.split(maxsplit=1) for l in (C6/'payload.sha').read_text().splitlines())}
    out={}
    with tarfile.open(C6/manifest['package']) as t:
        for member in t:
            name=Path(member.name).name
            if name not in ['main.qml','C2HdrWindow.qml','C2Surface.qml','StreamPair.js','PrrFrameSurface.qml','PlaybackSession.qml']:
                continue
            data=t.extractfile(member).read()
            assert hashlib.sha256(data).hexdigest()==checks[member.name]
            out[name]=data if name in ('PrrFrameSurface.qml','PlaybackSession.qml') else mw.build(name,data)
    out.update(mw.assets())
    return out


def stage(tmp):
    out=sources()
    packets,versions=base.setup(tmp,lambda k,s:out[k])
    compiler=next((qt.ROOT/'.venv/lib').glob('python*/site-packages/PySide6/Qt/libexec/qmlcachegen'))
    for k in ['main.qml','MotionPair.qml']:
        file=tmp/k
        file.write_bytes(out[k]);versions[k]=base.digest(out[k])
        subprocess.run([compiler,'--only-bytecode','-o',tmp/(k+'c'),file],check=True)
    act=tmp/'motion'
    act.mkdir()
    for name in ['base','gain']:
        for i in range(1,33):
            shutil.copyfile(REAL/f'{name}-{(i-1)%16+1}.ppm',act/f'{name}-{i}.ppm')
    p=tmp/'MotionPair.qml'
    p.write_text(p.read_text().replace('file:///tmp/x2v-prr-motion/',act.as_uri()+'/')
                 .replace('file:///tmp/x2v-prr-hdr/',(tmp/'material').as_uri()+'/'))
    p=tmp/'Harness.qml'
    p.write_text(mw.one(p.read_text().replace('v.requestId=1;v.operationEpoch=1;',
        'v.requestId=producer.activeRequest;v.operationEpoch=producer.operationEpoch;'),
        '    function globals(value)', '''    function transition(stage) {
        producer.posting=true;
        ++producer.operationEpoch;
        ++producer.activeRequest;
        producer.hdrPair(null);
        producer.lastPhase=stage;
        producer.posting=false;
    }
    property int frontSerial: lane.view && lane.view.front ? lane.view.front.packet.serial : 0
    property int landed: lane.view ? lane.view.lastPresent : 0
    property int presented: lane.view ? lane.view.submittedCount : 0
    property int epoch: lane.gateEpoch
    property bool monitoring:false
    property int drops:0
    onLayerVisibleChanged: if(monitoring && !layerVisible) ++drops
    function table(id) {Constants.hdrFullsizeLut="image://lutstore/LUT/"+id;}
    function switchSource(){producer.activeSource="other.mov";}
    function globals(value)'''))
    return packets,versions


def run(tmp):
    packets,hashes=stage(tmp)
    engine=base.QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',Delayed())
    engine.load(base.QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert engine.rootObjects()
    w=engine.rootObjects()[0]
    v=w.property
    ack=lambda:v('acks').toVariant()
    emitted=[]
    def feed(n,still=False,**extra):
        p=dict(packets[(n-1)%len(packets)])
        if not still:p.update(motion=True,width=486,height=364)
        p.update(serial=n,frameIndex=n,base=f'base-{n}.ppm',gain=f'gain-{n}.ppm')
        p.update(extra)
        emitted.append(n)
        w.snapshot(json.dumps(p))
    def landed(n):
        wait(lambda:v('layerVisible') and v('landed')==n)
    def back():
        wait(lambda:v('released') and not v('shared') and v('pageLoaded'))
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    w.setProperty('trial',True)
    w.setPhase('playing')
    feed(1)
    landed(1)
    w.setProperty('monitoring',True)
    for i in range(2,9):
        feed(i)
        landed(i)
    w.setProperty('monitoring',False)
    assert not v('drops') and v('epoch')==1
    w.transition('paused')
    assert not v('layerVisible') and v('shared')
    feed(9,True)
    landed(9)
    w.transition('playing')
    assert not v('layerVisible') and v('shared')
    feed(10)
    landed(10)
    for i in range(11,15):feed(i)
    landed(14)
    w.transition('ended')
    feed(15,True)
    landed(15)
    assert v('epoch')==1 and not v('pageLoaded')
    w.table('3-24')
    step(35)
    assert v('shared') and v('layerVisible')
    wait(lambda:any(e.get('event')=='updated-swap' for e in EVENTS))
    w.transition('playing')
    for i in range(16,20):
        feed(i);landed(i)
    step(235)
    assert v('shared') and not v('layerVisible')
    feed(20);landed(20)
    assert v('epoch')==1
    w.switchSource()
    back()
    feed(21);landed(21)
    w.setProperty('rear',False)
    back()
    w.setProperty('rear',True)
    feed(22);landed(22)
    w.revoke()
    back()
    assert v('epoch')==3
    wait(lambda:len(ack())==len(emitted))
    assert sorted(ack())==emitted,ack()
    assert not v('trialConflict') and not WARNINGS,WARNINGS
    assert sum(e.get('event')=='request' for e in EVENTS)==3
    report=dict(scope='Qt offscreen. C-generated low resolution motion and static PPMs, stock Lut.qml and HblLoader. No physical performance inference.',
                hashes=hashes,notifications=emitted,acks=ack(),warnings=WARNINGS,
                full_cycle_requests=1,drop_count=v('drops'),events=EVENTS)
    (OUT/'lease.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS',len(ack()),'acks;',v('epoch'),'leases;',v('drops'),'unintended drops')
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(log)
    with tempfile.TemporaryDirectory(dir=OUT) as d:run(Path(d))
