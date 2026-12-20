"""Integrate the sibling motion adapter and the real PlaybackSession without transport."""
import ast
import hashlib
import json
import tempfile
from pathlib import Path
from test_motion import (HERE,OUT,base,qt,mw,log,EVENTS,WARNINGS,
                         Delayed,QGuiApplication,step,wait,stage,sources)

PLAYER=HERE.parents[2]/'audit-play/hdr-output/motion-hdr'
def producer_transform(code):
    # The external builder creates output paths on import. Only call its pure transforms.
    p=PLAYER/'motion.py'
    tree=ast.parse(p.read_text())
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('one','surface','main')]
    env={'HERE':PLAYER}
    exec(compile(tree,str(p),'exec'),env)
    return env['surface'](code.decode())


def prepare(tmp):
    packets,hashes=stage(tmp)
    for packet in packets:
        packet.update(sdr="",sdrVia="B5")
        (tmp/'material'/('ready-%d.json'%packet['serial'])).write_text(json.dumps(packet))
    payload=sources()
    q=producer_transform(payload['PrrFrameSurface.qml'])
    hashes['PrrFrameSurface.qml']=hashlib.sha256(q.encode()).hexdigest()
    q=q.replace('import "FileRequests.js" as FileRequests','')
    q=q[:q.index('    function sendCmd')]+'''    function sendCmd(body,done) {
        session.cmd(body);
        if(done)done(200);
    }
''' + q[q.index('    // A serial is published'):]
    q=q[:q.index('    Timer {')]+'''    function pollState() {}
''' +q[q.index('    signal hdrPair'):]
    q=q[:q.index('    function motionReceipt')]+'''    function motionReceipt(body) {session.receipt(body);}
''' +q[q.index('    function motionWatermark'):]
    q=q.replace('file:///tmp/x2v-prr-hdr/',(tmp/'material').as_uri()+'/')
    q=q.replace('http://127.0.0.1:18763','')
    q=mw.one(q,'    function releaseHdr(serial) {',
          '    function releaseHdr(serial) {\n        session.track(serial);')
    assert all(x not in q for x in ['FileRequests.', 'http:', 'send(body)', '"POST"', '"PUT"'])
    (tmp/'PrrFrameSurface.qml').write_text(q)
    (tmp/'PlaybackSession.qml').write_bytes(payload['PlaybackSession.qml'])
    p=tmp/'Harness.qml'
    h=p.read_text()
    i=h.index('    function snapshot(')
    j=h.index('    C2HdrWindow {',i)
    h=h[:i]+'''    property var receipts:[]
    property var commands:[]
    property string phase: sessionModel.phase
    function start() {return sessionModel.open("clip");}
    function feedState(t) {producer.applyState(JSON.parse(t));}
    function serial(t) {producer.acceptMotionSerial(t);}
    function toggle(){return sessionModel.togglePlayback();}
    function seekTo(n){return sessionModel.seek(n);}
    function stop(){return sessionModel.stop();}
    PrrFrameSurface {
        id:producer
        session:sessionModel
        motionEnabled:true
        visible:false
    }
''' + h[j:]
    i=h.index('    QtObject {\n        id: sessionModel')
    j=h.index('    VideoGallery {',i)
    h=h[:i]+'''    PlaybackSession {
        id: sessionModel
        available:true;fresh:true;catalogReady:true
        clips:[{id:"clip",source:"test.mov",title:"Fixture",thumbnail:"",duration:5}]
        function track(n){win.acks=win.acks.concat([n]);}
        function receipt(r){win.receipts=win.receipts.concat([r]);}
        function cmd(s){win.commands=win.commands.concat([s]);}
    }
''' +h[j:]
    source=payload['main.qml'].decode()
    i=source.index('playbackController.active && !playbackController.error && playbackController.fresh &&')
    j=source.index(' &&',source.index('indexOf(playbackController.pendingOp)',i))
    cond=source[i:j].replace('playbackController.','sessionModel.')
    p.write_text(mw.one(h,'        allowed:win.safe','        allowed:win.safe && '+cond))
    return packets,hashes


def run(tmp):
    packets,hashes=prepare(tmp)
    print('adapter',hashes['PrrFrameSurface.qml'],flush=True)
    engine=base.QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',Delayed())
    engine.load(base.QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert engine.rootObjects()
    w=engine.rootObjects()[0]
    v=w.property
    arr=lambda key:v(key).toVariant()
    def serial(n,m=1,source='test.mov'):
        w.serial(f'{n+100}\n{source}\nM{m} {n} {148+n}\n')
    def state(n,phase,still=False):
        st=dict(schema=1,source='test.mov',generation=100+n,phase=phase,
                duration=5,position=n*.02,seekable=True)
        if still:st.update(index=packets[n-1]['frameIndex'],hdrSerial=n)
        w.feedState(json.dumps(st))
    def landed(n):wait(lambda:v('layerVisible') and v('landed')==n)
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    w.setProperty('trial',True)
    assert w.start()
    state(0,'playing')
    assert v('phase')=='playing'
    for i in range(1,17):
        serial(i)
        landed(i)
        if i==1:w.setProperty('monitoring',True)
        if i%4==0:state(i,'playing')
        assert v('layerVisible') and v('epoch')==1
    w.setProperty('monitoring',False)
    assert not v('drops') and w.toggle()
    assert not v('layerVisible') and v('shared')
    state(17,'paused',True)
    landed(17)
    assert w.seekTo(3)
    assert v('shared') and not v('layerVisible')
    state(18,'paused',True)
    landed(18)
    assert w.toggle()
    state(19,'playing')
    serial(19)
    landed(19)
    serial(19) # Duplicate notification.
    serial(20,source='other.mov')
    assert v('landed')==19
    serial(20)
    landed(20)
    serial(21,0)
    serial(22)
    landed(22)
    w.table('3-24')
    for n in range(23,29):
        serial(n)
        step(35)
    landed(28)
    assert v('shared') and v('epoch')==1
    state(29,'ended',True)
    landed(29)
    assert v('shared') and v('epoch')==1 and not v('pageLoaded')
    w.stop()
    wait(lambda:v('released') and not v('shared') and v('pageLoaded'))
    wait(lambda:len(arr('acks'))==28)
    acks=arr('acks')
    assert sorted(acks)==[n for n in range(1,30) if n!=21],acks
    receipts=[r.split() for r in arr('receipts')]
    assert all(len(r)==5 and r[0]=='M1' and int(r[1])>=max(map(int,r[2:])) for r in receipts)
    assert receipts[-1]==['M1','28','0','0','0'],receipts[-1]
    assert sum(e.get('event')=='request'for e in EVENTS)==1
    assert sum(e.get('event')=='release-request'for e in EVENTS)==1
    assert not WARNINGS and not v('trialConflict'),WARNINGS
    report=dict(scope='Offline Qt. Unchanged PlaybackSession, C6 + pure B5 PrrFrameSurface motion adapter. Commands and serial input injected locally, receipt transport captured. Real held and motion image payloads. No camera, service, file writes by the player, or physical FPS assertions.',
                hashes=hashes,acks=acks,receipts=receipts,commands=arr('commands'),
                requests=v('epoch'),drop_count=v('drops'),events=EVENTS)
    (OUT/'joint.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS',len(acks),'acks;',v('epoch'),'lease;',v('drops'),'drops;',receipts[-1])
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(log)
    with tempfile.TemporaryDirectory(dir=OUT) as d:run(Path(d))
