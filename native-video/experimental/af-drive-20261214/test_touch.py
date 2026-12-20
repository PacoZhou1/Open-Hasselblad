"""Use the stock HblTouchArea, the candidate's handlers and Qt touch events."""
import os,sys,tempfile,shutil
os.environ.update(QT_QPA_PLATFORM="offscreen",QT_QUICK_BACKEND="software",QT_LOGGING_RULES="qml.info=false")
from PySide6.QtCore import QUrl, QPoint
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from pathlib import Path
from build import ROOT,OUT
if __name__=='__main__' and len(sys.argv)>1:
    candidate=Path(sys.argv[1]).resolve()
    if not (candidate/'ui/X2VLiveViewImage.qml').is_file():
        raise SystemExit("expected extracted candidate with ui/X2VLiveViewImage.qml")
    OUT=candidate

def text():
    img=(OUT/'ui/X2VLiveViewImage.qml').read_text()
    def region(a,b):
        i=img.index(a)
        return img[i:img.index(b,i+len(a))]
    hint='identificationBlocksDouble' in img
    tracking=(OUT/'ui/VideoTouchTracking.qml').read_text()
    if hint:
        a=tracking.index('    readonly property bool identificationBlocksDouble:')
        b=tracking.index('    readonly property bool canPreview:',a)
        logic=tracking[a:b].replace('Camera.','root.').replace('viewModel','root.viewModel')
    else:
        logic=''
    return '''import QtQuick
Rectangle {
    id: root; width: 800; height: 500
    property int seeds: 0
    property int cancels: 0
    property int zooms: 0
    property int feedback: 0
    property int hints: 0
    property int object_detection: 0
    property int focus_mode: 4
    property int focus_area: 2
    property bool tracking: true
    property bool ready: true
    property bool pending: touchVot.previewPending
    property alias viewModel: vm
    QtObject {
        id: vm
        property bool screenBack:true
        property bool isAfDisabledByFocusRingInMf:root.focus_mode===8
        property bool swipingControlScreen:false
        property bool isZoomed:false
        function zoom(x,y) { root.zooms++ }
        function isClickOnObjectBox(pt) { return false }
    }
    QtObject {
        id: touchVot
        property bool trialEnabled:true
        property bool canPreview: root.tracking
        property bool canRoute: root.tracking && root.ready
        property bool videoMode:true
        property string navigationContext:"viewfinder"
        property bool ownsInput:false
        property bool previewPending:false
''' + logic + '''
        function controlEvent(a,b) { if (a==="tracking_hint") root.hints++ }
        function preview(pt) { root.feedback++; previewPending=true }
        function cancel() { root.cancels++; previewPending=false; ownsInput=false }
        function tap(pt) { root.seeds++; previewPending=false; ownsInput=true }
        function clearPressFeedbackIfIdle(a) { if (!ownsInput) previewPending=false }
    }
    HblTouchArea {
        id: dragArea; anchors.fill:parent; doubleClickInterval:400
        property bool canClick:true
        property bool canMoveFocusPointBackScreen:false
        property bool canMoveSpotCircleBackScreen:false
        property point focusPointBeforeClick:Qt.point(0,0)
        Timer { id:tapToAfTimer }
        Timer { id:focusPointTimer }
        function traceVotInput(a,b,c) {}
        function stopTapToAf() {}
        onClicked: (pt)=> handleOnClicked(pt)
''' + region('        Timer {\n            id: votSingleTap','        onPressAndHold:') + region('        function handleOnClicked(pt: point)','            if (!canClick)') + '''
        }
    }
}
'''

def test():
    app=QGuiApplication([])
    touch=QTest.createTouchDevice()
    with tempfile.TemporaryDirectory() as tmp:
        file=Path(tmp)/'Test.qml'
        shutil.copy(ROOT/'native-video/experimental/raw-proxy-product-gui-coexist-candidate/payload/stock/components/HblTouchArea.qml',file.parent)
        file.write_text(text())
        cases=[(True,True,2,0,4,(1,0,0,0)),(True,True,120,0,4,(2,0,0,0)),
               (False,True,2,0,8,(0,0,1,0)),(True,False,2,0,4,(0,0,0,0))]
        if 'identificationBlocksDouble' in file.read_text():
            cases.extend([(False,True,2,k,4,(0,0,0,1)) for k in (1,2)])
            cases.extend([(False,True,2,1,8,(0,0,1,0)),(False,True,None,1,4,(0,0,0,0))])
        for enabled,ready,dx,det,mode,expected in cases:
            v=QQuickView()
            v.setSource(QUrl.fromLocalFile(str(file)))
            obj=v.rootObject()
            assert obj
            obj.setProperty("tracking",enabled)
            obj.setProperty("ready",ready)
            obj.setProperty("object_detection",det)
            obj.setProperty("focus_mode",mode)
            v.show()
            QTest.qWait(30)
            for x in ([222] if dx is None else [222,222+dx]):
                pos=QPoint(x,244)
                QTest.touchEvent(v,touch).press(0,pos,v).commit()
                QTest.qWait(15)
                QTest.touchEvent(v,touch).release(0,pos,v).commit()
                QTest.qWait(55)
            got=tuple(obj.property(k) for k in ('seeds','cancels','zooms','hints'))
            print('AF route',enabled,ready,dx,det,mode,got)
            assert got==expected and not obj.property('pending')
            v.close()
            v.deleteLater()
            app.processEvents()

if __name__=='__main__':
    from pathlib import Path
    test()
