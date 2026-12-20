import QtQuick
import QtQuick.Window
import com.hasselblad.constants
import "qrc:/qt/qml/app/qml/components" as Stock

Item {
    id: view
    objectName: "x2vStreamFrame"
    required property var channel
    required property var snap
    required property var provider
    required property var table
    required property string prefix
    required property int epoch
    property bool retired: false
    property bool reported: false
    readonly property bool sameTarget: Window.window === channel.displayWindow &&
                                       !!table && table.Window.window === Window.window
    readonly property bool resident: base.status===Image.Ready && gain.status===Image.Ready
    readonly property bool sized: base.sourceSize.width===snap.width && gain.sourceSize.width===snap.width &&
                                  base.sourceSize.height===snap.height && gain.sourceSize.height===snap.height
    readonly property bool failed: base.status===Image.Error || gain.status===Image.Error ||
                                   (resident && !sized) || shader.status===ShaderEffect.Error
    // The native scenegraph reports Uncompiled even on a verified pixel readback.
    // A ready pair can be staged; frameSwapped is tracked separately by the channel.
    readonly property bool complete: !retired && !failed && resident && sized && sameTarget
    anchors.fill: parent
    visible: !retired && resident && !failed && sameTarget && channel.permitted &&
             channel.current(snap,true) && (channel.pending===view || (channel.front===view && channel.matched))
    z: channel.front===view ? 2 : 1
    onCompleteChanged: Qt.callLater(check)
    onFailedChanged: Qt.callLater(check)
    Component.onCompleted: Qt.callLater(check)
    Component.onDestruction: {
        if (!reported && provider) {
            reported=true;
            provider.releaseHdr(snap.serial);
        }
    }
    function retire() {
        if (retired) return;
        retired=true;
        destroy();
    }
    function check() {
        if (retired || !channel || channel.epoch!==epoch) return;
        if (failed || !sameTarget) channel.reject(view,"invalid-texture");
        else if (complete) channel.commit(view);
    }
    Image {
        id: base
        visible: false
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        cache: false; asynchronous: true
        source: view.retired ? "" : view.prefix + view.snap.base
    }
    Image {
        id: gain
        visible: false
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        cache: false; asynchronous: true
        source: view.retired ? "" : view.prefix + view.snap.gain
    }
    Stock.HblImageShader {
        id: shader
        anchors.centerIn: parent
        image: base
        gainmapImage: gain
        lutImage: view.table
        fragmentShader: Constants.imageFragmentShaderFilename
        baseGamma: 2.2; gainmapGamma: 1
        minimumGainmapValue: 0; maximumGainmapValue: 4
        hdrCapacityMin: 0; hdrCapacityMax: 4
        epsilonBase: 0; epsilonTarget: 0
        renderGainmap: false; overExposureRunning: false
    }
}
