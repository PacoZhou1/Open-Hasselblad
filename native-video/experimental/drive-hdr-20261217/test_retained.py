"""Simulate deliberately late / abandoned HDR table handovers, without device I/O."""
import json,sys,tempfile,time,shutil
from pathlib import Path
from test_live import h,qt,content,W,setup,one,step,wait

def probe(tmp,rel):
    src=setup(tmp,content(rel))
    qml=tmp/'Harness.qml'
    s=one(qml.read_text(),'    property int got:wire.received','''    property int got:wire.received
    property int bridged:lane.view?lane.view.retainedSwaps:0
    property bool mayBridge:!!lane.view && lane.view.liveBridge
    property bool tableOK:!!lane.view && lane.view.tableReady
    property string tableName:lane.view?lane.view.landedUrl:""
    function adjustHeadroom(n){Constants.panelHeadRoom=n}''')
    qml.write_text(s)
    engine=h.base.QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',h.Delayed())
    engine.load(h.base.QUrl.fromLocalFile(str(qml)))
    assert engine.rootObjects(),qt.WARN
    w=engine.rootObjects()[0]
    v=w.property
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    def send(n):
        for name in ('base','gain'):
            f=tmp/f'motion/{name}-{n}.ppm'
            shutil.copyfile(f,src/f'{name}.partial')
            (src/f'{name}.partial').replace(src/f'{name}{(n-1)%3}.ppm')
        (src/'next').write_text(f'L1 275 {int(v("owner"))} {n} {(n-1)%3} {n} {n*83333} {time.time_ns()//1000000}\n')
        (src/'next').replace(src/'serial')
    assert w.startLive()
    wait(lambda:(src/'request').read_text().startswith('L1 275 '))
    for n in range(1,4):
        send(n);step(137)
        if v('layerVisible'):break
    assert v('layerVisible') and v('shared') and v('tableOK')
    original=v('tableName')
    # Simulated native LUT load takes 680ms. It must still end the trial once
    # at the original 500ms timeout even if valid live frames are arriving.
    w.table('3-32')
    wait(lambda:v('mayBridge'),200)
    step(20)
    send(n+1);wait(lambda:v('bridged')>=1,200)
    assert v('tableName')==original and not v('tableOK') and v('shared')
    before=v('bridged')
    w.adjustHeadroom(1.25);step(10)
    assert not v('mayBridge')
    send(n+2);step(92)
    assert v('bridged')==before and not v('tableOK')
    wait(lambda:v('retired') and v('released') and v('pageLoaded'),2500)
    step(325)
    assert not v('layerVisible') and not v('shared')
    assert [e[2]for e in h.EDGES if e[1]=='high']==[True,False]
    assert v('exitReason')=='lut-timeout',v('exitReason')
    assert not h.WARNINGS,h.WARNINGS
    r=dict(package=json.loads((rel/'manifest.json').read_text())['sha256'],
           retained=before,headChangeBlocked=True,edges=h.EDGES,reason=v('exitReason'))
    (rel.parent/'retained.json').write_text(json.dumps(r,indent=2)+'\n')
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)
    print('PASS',r['reason'],before)

if __name__=='__main__':
    app=h.QGuiApplication([])
    assert app.platformName()=='offscreen'
    h.qt.qInstallMessageHandler(h.message)
    with tempfile.TemporaryDirectory(dir=W)as d:probe(Path(d),W/'20261217t8/release')
