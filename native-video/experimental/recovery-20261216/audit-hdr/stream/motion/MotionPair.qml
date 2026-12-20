import QtQuick

// Created in the window that samples the pair. Never move an Image across contexts.
Item {
    id: slot
    objectName: "x2vHdrSlot"
    anchors.fill: parent
    visible: false
    required property var sink
    required property var producer
    required property var packet
    required property double accepted
    property bool retired: false
    property bool handedBack: false
    readonly property alias base: baseImage
    readonly property alias gain: gainImage
    readonly property string directory: packet.motion===true ?
        "file:///tmp/x2v-prr-motion/" : "file:///tmp/x2v-prr-hdr/"
    readonly property bool loaded: baseImage.status===Image.Ready && gainImage.status===Image.Ready
    readonly property bool invalid: baseImage.status===Image.Error || gainImage.status===Image.Error ||
        (loaded && (baseImage.sourceSize.width!==packet.width ||
         baseImage.sourceSize.height!==packet.height || gainImage.sourceSize.width!==packet.width ||
         gainImage.sourceSize.height!==packet.height))
    function check() {
        if (retired || !sink || sink.retired || sink.pending!==slot) return;
        if (invalid) sink.rejectPair(slot,"image-error");
        else if (loaded) sink.commitPair(slot);
    }
    function retire() {
        if (retired) return;
        retired=true;
        destroy();
    }
    onLoadedChanged: Qt.callLater(check)
    onInvalidChanged: Qt.callLater(check)
    Component.onCompleted: Qt.callLater(check)
    Component.onDestruction: {
        if (!handedBack && producer && packet) {
            handedBack=true;
            producer.releaseHdr(packet.serial);
        }
    }
    Image {
        id: baseImage
        anchors.fill: parent
        asynchronous: true; cache: false; visible: false
        fillMode: Image.PreserveAspectFit
        source: slot.retired ? "" : slot.directory+slot.packet.base
    }
    Image {
        id: gainImage
        anchors.fill: parent
        asynchronous: true; cache: false; visible: false
        fillMode: Image.PreserveAspectFit
        source: slot.retired ? "" : slot.directory+slot.packet.gain
    }
}
