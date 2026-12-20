"""Actual B5 state adapter and StillPair consumer, with no network transport."""
import ast
import json
from pathlib import Path
import tempfile
import tarfile
from test_stream import (stage,HERE,OUT,qt,QQmlApplicationEngine,QUrl,QObject,wait,QTest,
                         QGuiApplication,QQuickWindow)
from b5_panel import B5,GUI,PIN,digest

PLAYER=HERE.parents[1]/'audit-play/hdr-output'


def adapter():
    # Only the two pure source transformations. The separate builder has
    # environment/output setup at import time and is not imported here.
    path=PLAYER/'still_player.py'
    tree=ast.parse(path.read_text())
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('one','surface')]
    env=dict(HERE=PLAYER)
    exec(compile(tree,str(path),'exec'),env)
    m=json.loads((B5/'manifest.json').read_text())
    b=B5/m['package']
    assert digest(b.read_bytes())==PIN
    with tarfile.open(b) as archive:
        src=archive.extractfile('payload'+GUI+'/PrrFrameSurface.qml').read().decode()
    return env['surface'](src)


def prepare(tmp):
    packets=stage(tmp)
    folder=tmp/'material'
    for p in packets:
        p['source']='test.mov';p['generation']=100+p['serial']
        if p['serial']==4:p['generation']+=8
        (folder/('ready-%s.json'%p['serial'])).write_text(json.dumps(p))
    s=adapter()
    original_hash=digest(s.encode())
    s=s.replace('import "FileRequests.js" as FileRequests','')
    s=s[:s.index('    function sendCmd')]+'''
    function sendCmd(body,done) {
        if (body.indexOf("hdr-release ")===0) session.released(Number(body.slice(12).trim()));
    }
''' + s[s.index('    // A serial is published'):]
    s=s[:s.index('    Timer {')]+'''
    function pollState() {}
''' + s[s.index('    signal hdrPair'):]
    s=s.replace('file:///tmp/x2v-prr-hdr/',folder.as_uri()+'/').replace('http://127.0.0.1:18763','')
    assert 'FileRequests.' not in s and 'POST' not in s.replace('acknowledges POST','')
    (tmp/'PrrFrameSurface.qml').write_text(s)
    h=(tmp/'Harness.qml').read_text()
    h=h[:h.index('    QtObject {\n        id: surface')]+'''
    QtObject {
        id: playback
        property string phase: "idle"
        signal commandRequested(var command)
        function applyPlayerSnapshot(st) { phase=st.phase }
        function released(n){lane.releases=lane.releases.concat([n]);}
    }
    PrrFrameSurface {
        id: surface
        session:playback
        visible:false
        activeSession:1
        activeRequest:1
        activeSource:"test.mov"
    }
'''+h[h.index('    Loader {'):]
    h=h[:h.index('    function clear()')]+'''
    function clear(){ surface.retire(); }
    function feedState(json){ surface.applyState(JSON.parse(json)); }
}'''
    (tmp/'Harness.qml').write_text(h)
    return packets,original_hash


def check(tmp):
    packets,version=prepare(tmp)
    engine=QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',qt.LutStore())
    engine.load(QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert len(engine.rootObjects())==1
    win=engine.rootObjects()[0]
    view=lambda:win.findChild(QObject,'x2vVideoPanel')
    ack=lambda:win.property('releases').toVariant()
    shown=lambda:view().property('shownSerial')
    wait(lambda:view() is not None and view().property('permitted'))
    def send(i,phase='paused'):
        p=packets[i-1]
        win.feedState(json.dumps(dict(schema=1,source='test.mov',generation=100+i,
                                    hdrSerial=i,index=p['frameIndex'],phase=phase)))
    send(1)
    wait(lambda:shown()==1)
    send(1)
    QTest.qWait(30)
    assert ack()==[]
    send(2)
    wait(lambda:shown()==2 and ack()==[1])
    win.clear()
    wait(lambda:shown()==0 and 2 in ack())
    send(3,'ended')
    wait(lambda:shown()==3)
    QTest.qWait(220)
    assert shown()==3 and 3 not in ack()
    send(4)
    wait(lambda:shown()==0 and 3 in ack() and 4 in ack())
    send(5)
    win.clear()
    wait(lambda:5 in ack() and not shown())
    send(6,'playing')
    wait(lambda:6 in ack() and not shown())
    win.setProperty('hbm',False)
    send(7)
    wait(lambda:7 in ack() and not shown())
    win.setProperty('hbm',True)
    send(8)
    wait(lambda:shown()==8)
    win.setProperty('rear',False)
    wait(lambda:8 in ack() and not shown())
    assert sorted(ack())==list(range(1,9)),ack()
    report=dict(scope='B5 StillPair QML adapter with simulated host window, synthetic playback states, local manifests, no network or camera.',
                surface_sha256=version,acks=ack(),checks=['pause','duplicate','advance','revoke',
                    'hold-end','manifest-mismatch','abort-inflight','playing-fallback','no-hbm','evf'])
    (OUT/'b5-state.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)
    win.close()
    engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory(dir=OUT)as name:
        check(Path(name))
