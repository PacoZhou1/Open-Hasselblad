import QtQuick
import QtQuick.Window
import com.hasselblad.constants
import com.hasselblad.luts
import "qrc:/qt/qml/app/qml/components" as Stock

Window {
    id: surface
    objectName: "x2vVideoHdrWindow"
    title: "playback"
    color: "black"
    required property var control
    required property var snap
    required property var hostWindow
    required property var producer
    property bool retired: false
    property int swaps: 0
    property int animations: 0
    property double started: Date.now()
    readonly property string prefix: "file:///tmp/x2v-prr-hdr/"
    width: Constants.backScreenSize.width
    height: Constants.backScreenSize.height
    transientParent: hostWindow
    flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
    visibility: !retired && control.owned && control.view===surface && control.usable && ready &&
                Constants.hdrRendering ? Window.FullScreen : Window.Hidden
    readonly property int shaderState: effect.status
    readonly property bool loaded: base.status===Image.Ready && gain.status===Image.Ready
    readonly property bool failed: base.status===Image.Error || gain.status===Image.Error ||
        lut.status===Image.Error || effect.status===ShaderEffect.Error ||
        (loaded && (base.sourceSize.width!==972 || base.sourceSize.height!==728 ||
                   gain.sourceSize.width!==972 || gain.sourceSize.height!==728))
    readonly property bool ready: !retired && loaded && !failed && lut.hasRetainedContent &&
        lut.status===Image.Ready && lut.width>0 && lut.Window.window===surface &&
        String(lut.source)===String(Constants.hdrFullsizeLut) &&
        String(lut.source).indexOf("image://lutstore/")===0 && Constants.panelHeadRoom>0 &&
        String(Constants.imageFragmentShaderFilename)==="qrc:/shaders/photo.frag.qsb"
    function changed() {
        if (retired || !control || control.view!==surface) return;
        if (failed || (control.owned && !ready)) control.leave("resource-loss");
        else if (ready && !control.owned) control.acquire();
    }
    onReadyChanged: Qt.callLater(changed)
    onFailedChanged: Qt.callLater(changed)
    onAfterAnimating: if(!retired && ready && visible) ++animations
    onFrameSwapped: {
        if (retired || !visible || !ready || !control || !control.showing) return;
        ++swaps;
        if (swaps===1) {
            control.swapped(surface);
            console.info("X2V_C2_SWAP",JSON.stringify({serial:snap.serial,frame:snap.frameIndex,
                elapsed:Date.now()-started,w:width,h:height,anim:animations,shader:effect.status,
                weight:effect.weight,headroom:Constants.panelHeadRoom,hostActive:hostWindow.active,
                viewActive:active,lut:String(lut.source),input:"transparent"}));
            if (control.diagnostic) grab.restart();
        }
    }
    onClosing:(event)=> {event.accepted=false; if(!retired)control.leave("window-close");}
    onActiveChanged: if(active && !retired) Qt.callLater(focusCheck)
    onVisibleChanged: if(visible && !retired)Qt.callLater(focusCheck)
    function focusCheck() {
        if (!retired && active && control && control.owned && !hostWindow.activeFocusItem) {
            hostWindow.requestActivate();
            verifyFocus.restart();
        }
    }
    Timer {
        id:verifyFocus;interval:120
        onTriggered: {
            if(surface.retired || !surface.control || !surface.control.owned)return;
            if (!surface.hostWindow.activeFocusItem)
                surface.control.leave("unexpected-focus");
            else surface.control.note("input-main");
        }
    }
    Component.onDestruction: if(producer && snap) producer.releaseHdr(snap.serial)
    Lut {
        id: lut
        objectName: "x2vVideoHdrLut"
        lutSource: surface.retired ? "" : Constants.hdrFullsizeLut
    }
    Item {
        id: imageLayer
        anchors.fill: parent
        Image {
            id: base
            anchors.fill: parent
            asynchronous:true; cache:false; visible:false
            fillMode:Image.PreserveAspectFit
            source:surface.retired ? "" : surface.prefix+surface.snap.base
        }
        Image {
            id: gain
            anchors.fill:parent
            asynchronous:true; cache:false; visible:false
            fillMode:Image.PreserveAspectFit
            source:surface.retired ? "" : surface.prefix+surface.snap.gain
        }
        Stock.HblImageShader {
            id: effect
            anchors.centerIn:parent
            image:base
            gainmapImage:gain
            lutImage:lut
            fragmentShader:Constants.imageFragmentShaderFilename
            baseGamma:2.2; gainmapGamma:1
            minimumGainmapValue:0; maximumGainmapValue:4
            epsilonBase:0; epsilonTarget:0
            hdrCapacityMin:0; hdrCapacityMax:4
            renderGainmap:false; overExposureRunning:false
        }
    }
    Timer {
        id: grab
        interval:430
        onTriggered: {
            if (!surface.control || !surface.control.diagnostic || !surface.control.showing ||
                surface.retired || !surface.swaps) return;
            var serial=surface.snap.serial;
            var path="/tmp/x2v-prr-hdr/card-"+serial+".png";
            var ok=imageLayer.grabToImage(function(out) {
                if (surface.retired || !surface.control || !surface.control.showing ||
                    surface.control.view!==surface || !surface.control.diagnostic) return;
                console.info("X2V_C2_READ",serial,out.saveToFile(path));
            });
            console.info("X2V_C2_GRAB",serial,ok);
        }
    }
}
