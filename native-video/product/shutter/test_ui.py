import os,sys,tempfile
os.environ.update(QT_QPA_PLATFORM="offscreen",QT_QUICK_BACKEND="software")
from PySide6.QtCore import QUrl,QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from package_ui import ROOT,G,V,data
from pathlib import Path
app=QGuiApplication([])
files,*_=data()
dest=ROOT/'local-verification/shutter-20261213/ui'
dest.mkdir(parents=True,exist_ok=True)
folder=tempfile.TemporaryDirectory()
d=Path(folder.name)
(d/'assets').mkdir()
def read(n):return files[G+V+'/'+n]
for n in ['DriveAttach.qml','assets/x2v_drive_video.png']:(d/n).write_bytes(read(n))
(d/'VideoDriveGrid.qml').write_text('import QtQuick\nItem {}')
(d/'Test.qml').write_text('''import QtQuick
Rectangle {
    id: root; width: 560; height: 312; color: "#171719"
    property bool videoMode: false
    property bool fresh: true
    property bool realTimer: true
    property bool rebuild: true
    property bool timerVisible: !videoMode && realTimer
    property bool extraLoaded: holder.item && holder.item.extraContent.length > 0 && holder.item.extraContent[0].active
    property string icon: holder.item ? holder.item.symbol.toString() : ""
    DriveAttach { id:a; stockRoot: root; recorder: root }
    function scan(){ a.scan(); }
    Rectangle {anchors.fill:parent;anchors.bottomMargin:92;color:"#54585c"}
    Text {x:27;y:28; text: "10 s";visible:root.timerVisible;color:"white";font.pixelSize:30}
    Loader {
        id: holder; active: root.rebuild; x:235; y:220
        sourceComponent: Component {
            Item {
                width:200;height:92
                objectName:"ControlScreen_driveControl"
                property alias symbol: glyph.source
                property alias extraContent: childContent.children
                Item {id:glyph; property url source: "stock.png"}
                Item {id:childContent;x:70;y:25}
                extraContent: root.realTimer ? timer : null
                Loader {id:timer;active:root.realTimer;sourceComponent:Text {text:"10 s";font.pixelSize:28;color:"white"}}
            }
        }
    }
}''')
qml=(d/'Test.qml').read_text()
gate=next(l.split('active: ')[1] for l in read("X2VLiveViewOverlay.qml").decode().splitlines() if 'active: ' in l and 'isDriveModeWithTimer' in l)
(d/'Test.qml').write_text(qml.replace('!videoMode && realTimer',gate.replace('root.videoDriveActive','root.videoMode').replace('root.viewModel.isDriveModeWithTimer','root.realTimer').replace('root.infoVisible','true').replace('root.viewModel.exposing','false').replace('root.showOnlyBottomRow','false')))
v=QQuickView()
v.setSource(QUrl.fromLocalFile(str(d/'Test.qml')))
assert v.rootObject()
v.show()
r=v.rootObject()
def pump():
 for i in range(4):app.processEvents()
def check(tag,video,timer,rebuilt=False):
 if rebuilt:
  r.setProperty('rebuild',False);pump();r.scan()
  r.setProperty('rebuild',True);pump()
 r.setProperty('realTimer',timer)
 r.setProperty('videoMode',video);r.scan();pump()
 z=[r.property(k) for k in ('timerVisible','extraLoaded','icon')]
 print(tag,z)
 assert z[:2]==[timer and not video]*2 and z[2].endswith("stock.png")!=video
 if video:
  grab=v.grabWindow()
  assert grab.save(str(dest/'indicator.png'))
  assert sum(grab.pixelColor(x,y).red()>180 for x in range(230,330) for y in range(222,310))>200
check('native',False,True)
check('video',True,True)
check('recreated',True,True,True)
check('timer',False,True)
check('single',False,False)
check('switch',True,False)
check('timer-appears',True,True)
check('back',False,True)
v.close()
