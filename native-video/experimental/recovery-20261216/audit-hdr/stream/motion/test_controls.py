"""Offscreen original C6 SDR fallback, VideoGallery controls and live consumer."""
import json,tempfile,shutil
from pathlib import Path
from test_joint import (prepare,base,qt,QGuiApplication,OUT,mw,step,wait,EVENTS,
                        WARNINGS,log,Delayed,sources)
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
import carry


def setup(tmp):
    packets,hashes=prepare(tmp)
    main=sources()['main.qml'].decode()
    i=main.index('                Item {\n                    id: prrFrames')
    s=main[i:main.index('                // H.264 clips:',i)]
    s=s.replace('rgbSurface.','producer.').replace('root.','win.')
    s=mw.one(s,'front = img === prrB ? 1 : 0;','''front = img === prrB ? 1 : 0;
                            win.loadedSource=String(img.source);''')
    for k in range(4):
        path=OUT.parents[2]/('audit-play/hdr-output/afternoon/sdr-%d.ppm'%(k+1))
        shutil.copyfile(path,tmp/f'bank{k}.ppm')
    p=tmp/'Harness.qml'
    h=mw.one(p.read_text(),'    property var receipts:[]','''    property bool measurePrr:false
    property string loadedSource:""
    property var receipts:[]''')
    h=mw.one(h,'        motionEnabled:true','        motionEnabled:true\n        frameFile:'+json.dumps(str(tmp/'frame.ppm')))
    h=mw.one(h,'playbackSurface: Component { Rectangle { color:"#404040" } }',
             'playbackSurface: Component {\n'+s+'        }')
    p.write_text(h)
    return packets,hashes


def run(tmp):
    plain=mw.build
    mw.build=lambda k,b:carry.build(k,plain(k,b))
    packets,hashes=setup(tmp)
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
    def both(n):
        wait(lambda:v('layerVisible') and v('landed')==n and
             v('loadedSource').endswith('?'+str(100+n)))
        assert w.isActive() and w.activeFocusItem() is not None
    def click(x,op):
        QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,QPoint(x,w.height()-40))
        assert any(c.startswith(op) for c in arr('commands')),arr('commands')
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    w.setProperty('trial',True)
    assert w.start()
    status(0,'playing')
    for n in range(1,5):serial(n);both(n)
    click(58,'pause')
    assert not v('layerVisible') and v('shared')
    status(5,'paused',True);both(5)
    click((w.width()+176)//2,'seek ')
    assert not v('layerVisible') and v('shared')
    status(6,'paused',True);both(6)
    click(58,'resume')
    status(7,'playing');serial(7);both(7)
    for n in range(8,17):serial(n);both(n)
    QTest.keyClick(w,Qt.Key_A)
    assert v('keys')==1
    click(w.width()-54,'stop')
    wait(lambda:v('released') and not v('shared') and v('pageLoaded'))
    wait(lambda:len(arr('acks'))==16)
    assert sorted(arr('acks'))==list(range(1,17))
    commands=[c.split()[0] for c in arr('commands') if not c.startswith('hdr-release')]
    assert commands==['open-hdr','pause','seek','resume','stop']
    assert v('epoch')==1 and not WARNINGS,WARNINGS
    r=dict(scope='Offscreen C6 SDR double buffer and gallery. Native inputs directed to main Qt window; no hardware, physical passthrough, luminance or frame-rate assertion.',
      transforms=hashes,commands=commands,keys=v('keys'),acks=arr('acks'),
      loaded_generations=16,leases=v('epoch'),album_loaded=v('pageLoaded'),
      active=w.isActive(),focus=w.activeFocusItem() is not None)
    (OUT/'controls.json').write_text(json.dumps(r,indent=2)+'\n')
    print('PASS',commands,r['focus'])
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(log)
    with tempfile.TemporaryDirectory(dir=OUT) as d:run(Path(d))
