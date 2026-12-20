"""Offscreen only: exercise discontinuities on the packaged C9 path including stop/next."""
import json,sys,tempfile
from pathlib import Path
from verify_release import read_version,HERE,E
sys.path.insert(0,str(HERE/'audit-hdr/stream/motion/c8'))
import test_hold as h
from test_hold import wait,step,qt

def exercise(folder,pack):
    packets,hashes=h.stage(folder,pack,True)
    path=folder/'Harness.qml'
    q=h.locked.one(path.read_text(),'    function start() {return sessionModel.open("clip");}', '''
    function start() {return sessionModel.open("clip");}
    function advance() {return sessionModel.openAdjacent(1);}
    readonly property string activeName: producer.activeSource
    readonly property int ownedCount: Object.keys(producer.hdrOwned).length
    readonly property string currentSource: lane.view && lane.view.front ? lane.view.front.packet.source : ""
    ''')
    q=h.locked.one(q,'title:"Fixture",thumbnail:"",duration:5}]',
       'title:"Fixture",thumbnail:"",duration:5},{id:"two",source:"two.mov",title:"Second",thumbnail:"",duration:5}]')
    path.write_text(q)
    engine=h.base.QQmlApplicationEngine()
    engine.addImportPath(str(folder))
    engine.addImageProvider('lutstore',h.Delayed())
    engine.load(h.base.QUrl.fromLocalFile(str(path)))
    w=engine.rootObjects()[0]
    v=w.property
    observations=[]
    def log(when):
        observations.append(dict(label=when,active=v('activeName'),front=v('currentSource'),
          shown=v('layerVisible'),epoch=v('epoch'),shared=v('shared'),sdr=v('loadedSource').split('?')[-1]))
        print(observations[-1],flush=True)
    def status(n,name='test.mov',phase='playing'):
        w.feedState(json.dumps(dict(source=name,generation=n+100,phase=phase,position=.4,
                                     duration=5,seekable=True)))
    def send(n,name='test.mov',m=1):
        w.serial(f'{n+100}\n{name}\nM{m} {n} {148+n}\n')
    def back():
        wait(lambda:v('released') and not v('shared') and v('pageLoaded'),2000)
        assert not v('layerVisible') and not v('currentSource')
    def landed(n,name='test.mov'):
        wait(lambda:v('layerVisible') and v('landed')==n)
        assert v('currentSource')==name
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    w.setProperty('trial',True)
    assert w.start()
    status(0);send(1);landed(1)
    log('clip-1')
    step(260)
    assert w.toggle()
    step(300)
    assert v('layerVisible') and v('epoch')==1
    log('pause-in-gap')
    assert w.stop()
    back()
    log('stopped-during-pause')
    send(2);step(50)
    assert not v('shared') and not v('layerVisible')
    assert w.start()
    status(2);send(3);landed(3)
    assert w.seekTo(2)
    step(260)
    assert v('layerVisible')
    assert w.advance()
    wait(lambda:v('activeName')=='two.mov')
    assert not v('layerVisible')
    send(4)
    status(4,'two.mov')
    send(5,'two.mov')
    landed(5,'two.mov')
    log('clip-2-after-seek')
    send(6);step(200)
    assert v('landed')==5 and v('currentSource')=='two.mov'
    w.setProperty('rear',False)
    back();log('display-owner-lost')
    w.setProperty('rear',True)
    send(7,'two.mov');step(180)
    assert not v('layerVisible') and not v('shared')
    log('display-owner-returned')
    assert w.stop()
    back()
    assert w.start()
    status(7);send(8);landed(8)
    prior=v('epoch')
    # SDR frames keep arriving, no valid gain planes. Fall back once only.
    for n in range(9,24):
        send(n,m=0);step(92)
    back()
    log('gain-only-outage')
    for n in (24,25):
        send(n);step(90)
    assert not v('layerVisible') and v('epoch')==prior
    assert v('loadedSource').endswith('?125')
    assert w.stop()
    back()
    step(110)
    log('last-exit')
    acks=v('acks').toVariant()
    assert sorted(acks)==[1,3,5,7,8,24,25],acks
    assert not h.WARNINGS,h.WARNINGS
    assert prior==4
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)
    return dict(observations=observations,acks=acks,hashes=hashes,
          scope='Qt software, simulated controls and frame notifications. No panel or device operation.')

if __name__=='__main__':
    app=h.QGuiApplication([])
    qt.qInstallMessageHandler(h.message)
    assert app.platformName()=='offscreen'
    name='20261216c9'
    m,files=read_version(name)
    assert m['extra']['motion_probe'] and 'fail diagnostic_only' in (E/name/'release/activate.sh').read_text()
    pack={Path(k).name:v for k,v in files.items() if k.endswith(('.qml','.js'))}
    with tempfile.TemporaryDirectory(dir=E/name) as d:
        r=exercise(Path(d),pack)
    r.update(package=m['sha256'])
    (E/name/'interrupted.json').write_text(json.dumps(r,indent=2)+'\n')
