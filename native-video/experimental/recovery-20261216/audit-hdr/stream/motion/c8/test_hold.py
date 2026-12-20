"""Offline A/B against the exact C8 archive. Observe every opacity, visibility and cover edge."""
import hashlib,json,sys,tempfile,tarfile,subprocess,time
from pathlib import Path
import locked
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import test_controls as ui
import test_joint as joint
import test_motion as host
from test_motion import EVENTS
from test_joint import qt,base,QGuiApplication,Delayed,wait,step,WARNINGS,log
OUT=host.OUT/'c8'
C8=host.C6.parents[1]/'20261216c8/release'
EDGES=[]

def message(t,c,text):
    if text.startswith('X2V_EDGE '):
        EDGES.append(json.loads(text.partition(' ')[2]))
    else:log(t,c,text)


def payload(candidate):
    m=json.loads((C8/'manifest.json').read_text())
    pins={p:h for h,p in (l.split(maxsplit=1) for l in (C8/'payload.sha').read_text().splitlines())}
    out={}
    with tarfile.open(C8/m['package']) as tar:
        for f in tar:
            name=Path(f.name).name
            if name not in ('C2HdrWindow.qml','C2Surface.qml','StreamPair.js','VideoGallery.qml',
                           'PrrFrameSurface.qml','main.qml','PlaybackSession.qml','MotionPair.qml'):continue
            data=tar.extractfile(f).read()
            assert hashlib.sha256(data).hexdigest()==pins[f.name]
            out[name]=locked.build(name,data) if candidate else data
    return out


def stage(tmp,pack,candidate):
    ui.sources=joint.sources=host.sources=lambda:pack
    joint.producer_transform=lambda blob:blob.decode()
    packets,hashes=ui.setup(tmp)
    p=tmp/'Harness.qml'
    h=p.read_text().replace('!!videoHdr && videoHdr.showing','!!lane && lane.showing')
    h=h.replace('playbackController.','sessionModel.')
    stats=locked.standby.ROOT_STATS if candidate else ''
    h=locked.one(h,'    property bool measurePrr:false',stats+'''    property bool measurePrr:false
    property int sdrLoads:0
    onLoadedSourceChanged: ++sdrLoads
    function observe(k,x) {console.info("X2V_EDGE",JSON.stringify([Date.now(),k,x]));}
    onLayerVisibleChanged: {
        observe("showing",layerVisible)
        if(monitoring && !layerVisible) ++drops
    }
    Rectangle {anchors.fill:parent;color:"#25e197"}
    Item {opacity:lane.showing?0:1;onOpacityChanged:win.observe("live-opacity",opacity)}
    Item {opacity:lane.showing?0:1;onOpacityChanged:win.observe("content-opacity",opacity)}
    ''')
    h=locked.one(h,'    onLayerVisibleChanged: if(monitoring && !layerVisible) ++drops','')
    p.write_text(h)
    p=tmp/'VideoGallery.qml'
    g=p.read_text()
    assert g==pack['VideoGallery.qml'].decode().replace('import com.hasselblad.keys','')
    g=locked.one(g,'    property bool hdrBehind: false','''    property bool hdrBehind: false
    function observe(k,x) {console.info("X2V_EDGE",JSON.stringify([Date.now(),k,x]));}
    onHdrBehindChanged: observe("gallery",hdrBehind)
    onColorChanged: observe("gallery-alpha",color.a)''')
    g=locked.one(g,'sourceComponent: root.playbackSurface; opacity:',
        'sourceComponent: root.playbackSurface; onOpacityChanged: root.observe("sdr-opacity",opacity); opacity:')
    g=locked.one(g,'anchors.fill: parent; color: root.hdrBehind ? "transparent" : "black";',
        'anchors.fill: parent; onColorChanged:root.observe("cover-alpha",color.a); color: root.hdrBehind ? "transparent" : "black";')
    p.write_text(g)
    p=tmp/'C2Surface.qml'
    s=locked.one(p.read_text(),'    id: surface','''    id: surface
    function observe(k,x) {console.info("X2V_EDGE",JSON.stringify([Date.now(),k,x]));}
    Connections {
        target:surface
        function onVisibleChanged() {surface.observe("window",surface.visible);}
    }
    Connections {
        target:effect
        function onVisibleChanged() {surface.observe("shader",effect.visible);}
    }''')
    p.write_text(s)
    return packets,hashes


def run(tmp,candidate,*,archive=None,rhythm=None,stall=(1578,1320)):
    EVENTS.clear();WARNINGS.clear();EDGES.clear()
    packets,hashes=stage(tmp,archive if archive is not None else payload(candidate),candidate)
    engine=base.QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',Delayed())
    engine.load(base.QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert engine.rootObjects()
    w=engine.rootObjects()[0]
    v=w.property
    arr=lambda k:v(k).toVariant()
    def status(n,phase,still=False):
        st=dict(source='test.mov',generation=100+n,phase=phase,seekable=True,
                position=1.5,duration=5)
        if still:st.update(index=packets[n-1]['frameIndex'],hdrSerial=n)
        w.feedState(json.dumps(st))
    def serial(n):w.serial(f'{n+100}\ntest.mov\nM1 {n} {148+n}\n')
    def landed(n): wait(lambda:v('layerVisible') and v('landed')==n)
    samples=[]
    def sample(step_name):
        img=w.grabWindow()
        assert not img.isNull()
        samples.append(dict(event=step_name,marker=img.pixelColor(512,230).name(),
            hdr=v('layerVisible'),epoch=v('epoch'),sdr_loaded=v('sdrLoads'),
            last_sdr=v('loadedSource').split('?')[-1],shared=v('shared')))
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    w.setProperty('trial',True)
    assert w.start()
    status(0,'playing')
    serial(1);landed(1)
    wait(lambda:v('loadedSource')!='')
    step(18)
    sample('initial')
    start=len(EDGES)
    if rhythm is None:rhythm=[52,62,51,212,50,58,53,54,64,251,67,62,66,59,70]
    assert len(rhythm)==15
    t=time.monotonic()
    for i,delay in enumerate(rhythm,2):
        step(delay)
        if delay>180:sample('delayed-'+str(delay))
        serial(i)
        if i==6:w.table('3-24')
        if i%4==0:status(i,'playing')
    landed(16)
    sample('before-pause')
    assert w.toggle()
    step(stall[0])
    sample('pause-await')
    status(17,'paused',True);landed(17)
    assert w.seekTo(3)
    step(stall[1])
    if candidate:assert 17 in arr('acks')
    sample('seek-await')
    status(18,'paused',True);landed(18)
    assert w.toggle()
    status(19,'playing')
    serial(19);landed(19)
    for i in [20,21]:step(81);serial(i);landed(i)
    sample('resumed')
    dynamic=EDGES[start:]
    before=v('epoch')
    print('dynamic',candidate,'epochs',before,'changes',len(dynamic),samples,flush=True)
    if candidate:
        assert not dynamic,dynamic[:10]
        assert before==1 and all(x['marker']=='#25e197' and x['hdr'] for x in samples)
    else:
        assert before>=2 and any(not x['hdr'] for x in samples)
    wait(lambda:v('released') and not v('shared') and v('pageLoaded'),1500)
    sample('outage')
    for n in range(22,26):
        serial(n);step(85)
    sample('after-outage')
    if candidate:
        assert not v('layerVisible') and not v('shared') and v('epoch')==1
        assert v('loadedSource').endswith('?125') and samples[-1]['marker']!='#25e197'
    assert w.stop()
    wait(lambda:v('released') and not v('shared') and v('pageLoaded'))
    wait(lambda:len(arr('acks'))==25)
    assert sorted(arr('acks'))==list(range(1,26)),arr('acks')
    assert not WARNINGS,WARNINGS
    report=dict(candidate=candidate,hashes=hashes,delays_ms=rhythm,samples=samples,
        dynamic_changes=dynamic,epochs_before_timeout=before,final_epochs=v('epoch'),
        edges=list(EDGES),acks=arr('acks'),warnings=list(WARNINGS),
        standby=[v(k) for k in ('sdrParks','sdrSkips','sdrWakes','sdrWakeMax')]if candidate else None)
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)
    return report


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(message)
    for flag in ([True] if '--new' in sys.argv else [False,True]):
        with tempfile.TemporaryDirectory(dir=OUT) as d:
            report=run(Path(d),flag)
            (OUT/('locked.json' if flag else 'original.json')).write_text(json.dumps(report,indent=2)+'\n')
