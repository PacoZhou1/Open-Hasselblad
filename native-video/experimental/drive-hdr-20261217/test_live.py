"""Integrate the monitor lease with the guarded Qt foreground. No contact with a camera."""
import os,sys,json,time,tempfile,shutil,hashlib
from pathlib import Path
from drive_six import HERE, one
import live
sys.path[:0]=[str(HERE/'playback')]
from qt_fixture import h,qt,wait,step,prepare
from fixtures import OUT,sha
from test_drive import content
W=OUT.parent
os.environ['QML_XHR_ALLOW_FILE_WRITE']='1'

def setup(t,pack):
    prepare(t,True)
    inbox=t/'monitor';inbox.mkdir()
    for n in ['request','serial','ack']:(inbox/n).write_text('0\n')
    u=t/'Harness.qml'
    s=u.read_text()
    a=s.index('    C2HdrWindow {\n        id:lane')
    b=s.index('    Item {\n        id:main',a)
    s=s[:a]+'''    property int injectedPid:275
    property bool liveArmed:!wire.closing
    property bool retired:!wire.draining && wire.closing
    property int got:wire.received
    property int stale:wire.tooLate
    property int refused:wire.rejected
    property string exitReason:wire.reason
    property double owner:wire.lease
    property double ack:wire.acked
    function startLive() {return wire.begin()}
    function stopLive() {wire.close("test-exit")}
    LivePairs {
        id:wire
        directory:'''+json.dumps(inbox.as_uri()+'/')+'''
        permitted:win.safe && win.rear
        sourcePid:win.injectedPid
    }
    C2HdrWindow {
        id:lane
        active: !wire.closing
        diagnostic: true
        allowed: wire.permitted
        onTrialEnded: function(why){wire.close(why)}
        rgbSurface:wire
        mainContent:main
    }
''' + s[b:]
    u.write_text(s)
    for n in ('LivePairs.qml','StreamPair.js','C2HdrWindow.qml','MotionPair.qml'):
        parts=pack[n]
        if n=='MotionPair.qml':
            parts=parts.replace(b'file:///tmp/x2v-prr-motion/',(t/'motion').as_uri().encode()+b'/')
        (t/n).write_bytes(parts)
    # Identical Qt component, retaining the fixture's offscreen OEM import and edge probes.
    old=(t/'C2Surface.qml').read_text()
    assert pack['C2Surface.qml']==live.adapt_surface(qt_fixture_original()).encode()
    (t/'C2Surface.qml').write_text(live.adapt_surface(old))
    return inbox

def qt_fixture_original():
    from fixtures import patch
    return patch['C2Surface.qml'].decode()

def check(t,pack):
    src=setup(t,pack)
    h.EVENTS.clear();h.EDGES.clear();h.WARNINGS.clear();qt.WARN.clear()
    engine=h.base.QQmlApplicationEngine()
    engine.addImportPath(str(t));engine.addImageProvider('lutstore',h.Delayed())
    engine.load(h.base.QUrl.fromLocalFile(str(t/'Harness.qml')))
    assert engine.rootObjects(),(qt.WARN,h.WARNINGS)
    w=engine.rootObjects()[0];v=w.property
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    state=[];leases=[]
    def mark(case):
        state.append({k:v(k) for k in ['got','ack','stale','refused','exitReason','epoch','shared','released','layerVisible','landed']}|{'case':case})
    def start():
        wait(lambda:v('retired') and v('released'))
        assert w.startLive()
        assert not w.startLive()
        key=int(v('owner'));pid=v('injectedPid')
        if leases:assert key>leases[-1]
        leases.append(key)
        wait(lambda:(src/'request').read_text().startswith(f'L1 {pid} {key} '))
        return key
    def send(n,key,age=0,slot=None,pid=275):
        if slot is None:slot=(n-1)%3
        for tag in ('gain','base'):
            f=t/f'motion/{tag}-{1+(n-1)%16}.ppm'
            shutil.copyfile(f,src/f'{tag}.tmp')
            (src/f'{tag}.tmp').replace(src/f'{tag}{slot}.ppm')
        wall=time.time_ns()//1000000-age
        (src/'serial.tmp').write_text(f'L1 {pid} {key} {n} {slot} {500+n} {930000+n*83333} {wall}\n')
        (src/'serial.tmp').replace(src/'serial')
    def released():
        wait(lambda:v('released') and v('retired') and v('pageLoaded'),2400)
        assert not v('shared') and not v('layerVisible') and (src/'request').read_text().strip()=='0'
    def warm(key,n=1):
        # Allow first-table load to outlive the first frame while the producer
        # keeps running. A second offer is required; never advance via stale data.
        for j in range(n,n+3):
            send(j,key)
            step(154)
            if v('layerVisible'):
                assert v('got')>0
                return j
        raise AssertionError(h.EVENTS[-4:])
    key=start()
    send(1,key+1);step(60)
    send(1,key,pid=277);step(60)
    send(1,key,230);step(64)
    assert not v('shared') and v('got')==0 and v('stale')==1 and v('refused')>=2
    first=warm(key,2)
    mark('first')
    for n in range(first+1,19):
        if n==5:w.table('3-24')
        if n in (7,13):step(420)
        if n>4:wait(lambda:v('ack')>=n-3,450)
        send(n,key);step(82)
        assert v('shared') and v('layerVisible')
    mark('playing')
    send(18,key);step(62)
    assert v('got')==17
    w.setProperty('safe',False);released();mark('record')
    w.setProperty('safe',True);step(91)
    assert v('retired') and not v('shared')
    old=key;key=start();send(19,old);step(132)
    assert not v('shared') and not v('got')
    warm(key)
    w.setProperty('injectedPid',376);released();mark('newpid')
    w.setProperty('injectedPid',275)
    key=start();warm(key)
    step(570)
    assert v('layerVisible') and v('shared')
    released();mark('stalled')
    send(2,key);step(160)
    assert v('retired') and not v('shared')
    key=start()
    warm(key)
    w.setProperty('rear',False);released();mark('evf')
    w.setProperty('rear',True)
    assert v('retired') and not v('shared')
    key=start();released();mark('empty')
    assert not v('trialConflict') and not h.WARNINGS,(h.WARNINGS,qt.WARN)
    assert [s[2] for s in h.EDGES if s[1]=='high']==[True,False]*4,h.EDGES
    r=dict(cases=state,edges=h.EDGES,scope='offscreen Qt with mocked source, image fixtures and display service')
    print(state,flush=True)
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)
    return r

if __name__=='__main__':
    rel=W/sys.argv[1]/'release'
    pack=content(rel)
    if sys.argv[1]=='20261217t1':
        pack.update(live.scripts(pack.get))
    os.environ['QML_XHR_ALLOW_FILE_WRITE']='1'
    app=h.QGuiApplication([])
    assert app.platformName()=='offscreen'
    h.qt.qInstallMessageHandler(h.message)
    with tempfile.TemporaryDirectory(dir=W) as tmp:
        try:
            r=check(Path(tmp),pack)
        except AssertionError:
            print('Events',[(ev.get('event'),ev.get('t'),ev.get('serial')) for ev in h.EVENTS[-31:]],flush=True)
            print('Qt',h.WARNINGS[-3:],qt.WARN[-3:],flush=True)
            raise
    r['components']={k:sha(pack[k])for k in list(live.TRANSFORMS)+['LivePairs.qml']}
    (rel.parent/'live-tests.json').write_text(json.dumps(r,indent=2)+'\n')
