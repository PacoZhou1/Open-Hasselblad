import QtQuick
import QtQuick.Window
import com.hasselblad.constants
import "qrc:/qt/qml/app/qml/components" as Stock

// Created only under the existing playback window. All images and the
// borrowed LUT must be texture providers in that exact same window.
Item {
    id: card
    objectName: "x2vHdrProbeFrame"
    required property var owner
    required property var pair
    required property var targetWindow
    required property var table
    required property string folder
    required property int ticket
    property bool retired: false
    property bool presented: false
    readonly property int shaderState: effect.status
    readonly property bool windowMatch: Window.window === targetWindow &&
                                       !!table && table.Window.window === targetWindow
    readonly property bool allowed: !retired && !!owner && owner.token === ticket &&
                                    owner.permitted && owner.opened && windowMatch
    readonly property bool loaded: base.status === Image.Ready && gain.status === Image.Ready &&
                                   base.sourceSize.width === pair.width && base.sourceSize.height === pair.height &&
                                   gain.sourceSize.width === pair.width && gain.sourceSize.height === pair.height
    readonly property bool invalid: base.status === Image.Error || gain.status === Image.Error ||
                                    (base.status === Image.Ready && gain.status === Image.Ready && !loaded) ||
                                    effect.status === ShaderEffect.Error
    readonly property bool showing: allowed && loaded && !invalid && effect.status === ShaderEffect.Compiled
    anchors.fill: parent
    z: 2000
    visible: allowed && loaded && !invalid
    onInvalidChanged: if (invalid) Qt.callLater(check)
    onShowingChanged: if (showing) Qt.callLater(check)
    onLoadedChanged: if (loaded) Qt.callLater(check)
    Component.onCompleted: Qt.callLater(check)

    function check() {
        if (retired || !owner || owner.token !== ticket) return;
        if (!windowMatch || invalid) {
            owner.close(!windowMatch ? "context-mismatch" : "texture-or-shader-error");
            return;
        }
        if (allowed && loaded) {
            owner.note(showing ? "shader-ready" : "textures-ready");
            targetWindow.requestUpdate();
        }
    }

    Image {
        id: base
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        cache: false
        visible: false
        source: card.retired ? "" : card.folder + card.pair.base
    }
    Image {
        id: gain
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        cache: false
        visible: false
        source: card.retired ? "" : card.folder + card.pair.gain
    }
    Stock.HblImageShader {
        id: effect
        anchors.centerIn: parent
        image: base
        gainmapImage: gain
        lutImage: card.table
        fragmentShader: Constants.imageFragmentShaderFilename
        baseGamma: card.pair.baseGamma
        gainmapGamma: card.pair.gainmapGamma
        minimumGainmapValue: card.pair.minimumGainmapValue
        maximumGainmapValue: card.pair.maximumGainmapValue
        hdrCapacityMin: card.pair.capacityMin
        hdrCapacityMax: card.pair.capacityMax
        epsilonBase: card.pair.epsilonBase
        epsilonTarget: card.pair.epsilonTarget
        renderGainmap: false
        overExposureRunning: false
    }
    Connections {
        target: card.targetWindow
        enabled: card.showing && !card.presented
        function onFrameSwapped() {
            if (!card.showing || card.presented) return;
            card.presented = true;
            card.owner.didSwap(card.ticket);
        }
    }
    MouseArea {
        anchors.fill: parent
        enabled: card.allowed
        onClicked: card.owner.close("tap-frame")
    }
}
