"""A real Qt keyboard/focus transition with stock objects replaced by narrow stubs."""
import os
os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
from PySide6.QtCore import QUrl,Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
import tempfile
from pathlib import Path
from menu_candidate import menu, read_baseline

def extract(text,start,end):
    return text[text.index(start):text.index(end,text.index(start)+len(start))]

def harness():
    base,_=read_baseline()
    ui=menu(base)
    outer=extract(ui['main.qml'],'    property int menuGesture:', '    function consumeVideoKey(')
    inner=extract(ui['X2VMainContent.qml'],'    function returnFromVideoMenu()','    function keyPressed(')
    # Use local ids instead of the two proprietary QML singletons.
    outer=outer.replace('FocusProxy.Gui.popup_state','root.popup').replace('HblmTypes.E_GuiPopupState_None','0')
    inner=inner.replace('HblmTypes.E_SystemState_Active','1')
    return '''import QtQuick
Rectangle {
    id: root
    width: 800; height: 600
    property int videoShutterOverride: 3
    property int publishedSourcePid: 42
    property int popup: 0
    property bool guardWritable: true
    property bool videoMenuPending: false
    property bool isoWbShown: false
    property bool settingsOpen: false
    property int afNavigationUntil: 1000
    property var pendingRecordAfterExposure: null
    property var bodyKeys: ({idle:true, hardwareShutterReady:true,
        startCommandPending:false, isHalfPressEvent:function(ev){return ev.key===65}})
    property var modeTransition: ({active:false})
    property var recorder: ({videoMode:true,stopNeedsRetry:false})
    property var profileSelection: ({canRecord:true})
    property var rec: ({backendReady:true,phase:"idle"})
    property var drive: ({driveVisible:false})
    property var shutterAwait: ""
    property int shutterQueuedEdges: 0
    property var videoGallery: ({visible:false})
    property var experimentalUiLoader: ({item:{menuReturnAllowed:false}})
    property int returns: 0
    function stockState(){ return mainContentLoader.item.state }
    function uiLog(evt,detail) { }
'''+outer+'''
    Item {
        id: live
        focus:false
        Keys.onReleased: (e)=>root.consumeVideoHalfPress(e,true)
        Keys.onPressed: (e)=>root.consumeVideoHalfPress(e,false)
    }
    Loader {
        id: mainContentLoader
        focus:true
        sourceComponent: Component {
            Item { // X2VMainContent is an Item, not a second focus scope.
                id: root
                state:"main_menu"
                property bool videoHandoffControlled:false
                property var stateMachineViewModel: ({systemState:1,allowTransparentState:true})
                property var mainViewModel: ({mainMenu:{},controlScreen:{},
                    setLiveView:function(enable){ if(enable) switched() }})
                property var swipe_area: ({swiping:false,animatingSwipe:false})
                property var timeout_text_loader: ({active:false})
                signal switched()
                FocusScope {
                    id: control_drawer_loader
                    focus:true
                    property alias item: drawer
                    FocusScope { id:drawer; focus:true; Item {focus:true} }
                }
'''+inner+'''
            }
        }
        onLoaded: item.switched.connect(function(){
            root.returns++;
            item.state="liveview";
            live.forceActiveFocus();
        })
        Keys.onPressed: (e)=>root.consumeVideoHalfPress(e,false)
        Keys.onReleased: (e)=>root.consumeVideoHalfPress(e,true)
    }
}'''

if __name__=="__main__":
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)/"Focus.qml"
        src.write_text(harness())
        view=QQuickView()
        view.setSource(QUrl.fromLocalFile(str(src)))
        assert view.status()==QQuickView.Status.Ready,view.errors()
        view.show()
        view.requestActivate()
        assert QTest.qWaitForWindowActive(view,1000)
        q=view.rootObject()
        for k,blocked,normal in [('popup',1,0),('settingsOpen',True,False),('videoShutterOverride',0,3)]:
            q.setProperty(k,blocked)
            QTest.keyClick(view,Qt.Key_A)
            assert q.property('returns')==0 and not q.property('menuHeld'),k
            q.setProperty(k,normal)
        QTest.keyPress(view,Qt.Key_A)
        assert q.property('returns')==1 and q.property('menuHeld')
        QTest.keyRelease(view,Qt.Key_A)
        assert not q.property('menuHeld') and q.property('menuDrain')
        QTest.keyClick(view,Qt.Key_A)
        assert q.property('returns')==1
        view.close()
        print("PASS Qt: menu focus -> live focus on press, release after transfer, modal and still isolation")
