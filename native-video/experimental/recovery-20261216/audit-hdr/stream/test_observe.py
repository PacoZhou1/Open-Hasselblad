"""Check the independent swap witness while the shader status is Uncompiled."""
import os
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from test_stream import OUT,HERE,qt,QQmlApplicationEngine,QTest,QUrl,QObject,QGuiApplication,wait
import hdr_window_witness as observe

events=[]


def log(kind,ctx,s):
    if s.startswith('X2V_HDR_WITNESS '):
        events.append(json.loads(s.partition(' ')[2]))
    else:
        qt.messages(kind,ctx,s)


def run(tmp):
    mat=qt.prepare(tmp,False)
    shutil.copyfile(qt.DATA/'ready.json',mat/'ready.json')
    f=tmp/'PanelFrame.qml'
    f.write_bytes(observe.frame(f.read_bytes()))
    q=tmp/'Harness.qml'
    txt=q.read_text().replace('import com.hasselblad.constants','''import com.hasselblad.constants
import "qrc:/qt/qml/app/qml/components" as Stock''')
    txt=txt.replace('id: colorTable', 'id: colorTable')
    marker='''                        Item {
                            anchors.fill: parent'''
    assert txt.count(marker)==1
    q.write_text(txt.replace(marker,marker+'''
                            Image {
                                id: underlying
                                source:Constants.hdrFullsizeLut
                                visible:false
                            }
                            Stock.HblImageShader {
                                objectName:"stock_simulated_probe"
                                image:underlying
                                lutImage:colorTable
                                fragmentShader:Constants.imageFragmentShaderFilename
                            }'''))
    compiler=next((qt.ROOT/'.venv/lib').glob('python*/site-packages/PySide6/Qt/libexec/qmlcachegen'))
    subprocess.run([compiler,'--only-bytecode','-o',tmp/'check.qmlc',f],
                   check=True,env=dict(os.environ,TMPDIR=str(tmp)))
    engine=QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',qt.LutStore())
    engine.load(QUrl.fromLocalFile(str(q)))
    win=engine.rootObjects()[0]
    probe=lambda:win.findChild(QObject,'x2vHdrProbe')
    wait(lambda:probe() and probe().property('available'))
    assert win.open()
    wait(lambda:any(e['event']=='close-not-presented' for e in qt.EVENTS),3500)
    assert not any(e['event']=='swap' for e in qt.EVENTS)
    assert any(e['loadedSwaps'] and e['status']==1 and e['stock'] for e in events)
    assert all(e['enums']==[0,1,2] for e in events)
    report=dict(scope='Software offscreen Qt with actual uncompiled status. The second stock-like image uses a fixture texture. Renderer swaps are not HDR proof.',
                witness=events,baseline=qt.EVENTS)
    (OUT/'window-observation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(len(events),'events',events[-1])
    win.close()
    engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(log)
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        run(Path(d))
