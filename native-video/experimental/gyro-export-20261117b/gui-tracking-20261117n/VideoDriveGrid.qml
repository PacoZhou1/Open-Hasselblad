import QtQuick
import com.hasselblad.constants
import com.hasselblad.keys
import "qrc:/qt/qml/app/qml/components" as Stock
import "qrc:/qt/qml/app/qml/components/buttons" as Buttons
import "qrc:/qt/qml/app/qml/scripts/Keys.js" as MKeys

// Extend the native left grid only. Photo settings and enum routes remain intact.
Stock.HblGridView {
    id: root
    objectName: "x2vDriveModeSwitch"
    required property var recorder
    required property var extensionOwner
    required property Item popup
    property Item stockGrid: null
    property Item pageSwipe: null
    property Item nativeRightSide: null
    property bool attachedToNative: true
    readonly property bool dialogOpen: !!pageSwipe && pageSwipe.show === true
    readonly property bool attached: attachedToNative && !!stockGrid && stockGrid.srcModel.length === 6 && !!nativeRightSide
    readonly property bool inputAllowed: extensionOwner.canSwitchMode
    readonly property bool videoSelected: attached && currentIndex === 6
    readonly property var videoProfile: extensionOwner.recordingProfiles ? extensionOwner.recordingProfiles.selected : null
    property var entries: []
    x: stockGrid ? stockGrid.x : 0
    y: stockGrid ? stockGrid.y : 0
    width: stockGrid ? stockGrid.width : 0
    height: parent ? Math.max(0, parent.height - y - 8) : 0
    z: 1000
    visible: attached && extensionOwner.visible && popup.visible && !dialogOpen
    numCols: 2
    numRows: 4
    cellWidth: stockGrid ? stockGrid.cellWidth : 198.4
    cellHeight: Math.min(stockGrid ? stockGrid.cellHeight : 185.6, height / numRows)
    model: entries
    interactive: false
    boundsBehavior: Flickable.StopAtBounds

    function find(name) {
        var queue = [popup];
        for (var n = 0; queue.length && n < 512; ++n) {
            var item = queue.shift();
            if (!item) continue;
            if (item.objectName === name) return item;
            for (var i = 0; i < item.children.length; ++i) queue.push(item.children[i]);
        }
        return null;
    }
    function rebuild() {
        if (!attached) { entries = []; return; }
        var values = [];
        for (var i = 0; i < 6; ++i)
            values.push({nativeIndex: i, item: stockGrid.srcModel[i], video: false});
        values.push({nativeIndex: -1, item: null, video: true});
        entries = values;
        syncSelection();
    }
    function attach() {
        stockGrid = find("DriveModeGrid_root");
        pageSwipe = find("PopoverDriveMode_pageSwipe");
        if (!stockGrid || !stockGrid.parent || !stockGrid.parent.parent) return;
        // Native Row order: left_side / separator / right_side.
        var row = stockGrid.parent.parent;
        if (row.children.length < 3 || row.children[0] !== stockGrid.parent) return;
        nativeRightSide = row.children[2];
        root.parent = stockGrid.parent;
        rebuild();
    }
    function releaseNative() {
        // Deactivate restoring bindings before deferred QObject destruction.
        attachedToNative = false;
    }
    function syncSelection() {
        if (attached) currentIndex = recorder.videoMode ? 6 : stockGrid.currentIndex;
    }
    function isIndexSelectable(ix) {
        return ix >= 0 && ix < entries.length && inputAllowed &&
            (entries[ix].video || entries[ix].item.writable);
    }
    function select(ix, closePopup) {
        if (!isIndexSelectable(ix)) return false;
        currentIndex = ix;
        if (entries[ix].video) return extensionOwner.chooseVideoMode(true, popup);
        if (typeof recorder.setVideoMode === "function") recorder.setVideoMode(false);
        else recorder.videoMode = false;
        stockGrid.currentIndex = entries[ix].nativeIndex;
        stockGrid.setSelected(closePopup);
        return true;
    }
    function settings() {
        if (currentIndex < 0 || !isIndexSelectable(currentIndex)) return;
        var entry = entries[currentIndex];
        if (entry.video) { select(currentIndex, true); return; }
        stockGrid.currentIndex = entry.nativeIndex;
        if (entry.item.submenuName) stockGrid.openDialog(entry.item.submenuName);
        else select(currentIndex, true);
    }
    onVisibleChanged: {
        if (visible) { syncSelection(); forceActiveFocus(); }
        else if (stockGrid && popup.visible) stockGrid.forceActiveFocus();
    }
    onCurrentIndexChanged: {
        // Wheel/joystick browsing must update the native right-hand settings too.
        if (attached && currentIndex >= 0 && currentIndex < 6 && entries.length === 7)
            stockGrid.currentIndex = entries[currentIndex].nativeIndex;
    }
    onAttachedChanged: rebuild()
    Connections { target: recorder; ignoreUnknownSignals: true; function onVideoModeChanged() { root.syncSelection(); } }
    Connections {
        target: stockGrid; ignoreUnknownSignals: true
        function onSrcModelChanged() { root.rebuild(); }
        function onCurrentIndexChanged() { if (!recorder.videoMode) root.syncSelection(); }
    }
    // Capture native visibility only while its popup is shown. Capturing it
    // under a hidden ancestor would save false and keep the stock grid hidden.
    Binding { target: root.stockGrid; property: "visible"; value: false; when: root.attached && root.popup.visible; restoreMode: Binding.RestoreBindingOrValue }
    states: State {
        name: "video"; when: root.visible && root.videoSelected
        PropertyChanges { target: root.popup; footer: ""; footerAreaHeight: 0 }
    }
    Rectangle {
        id: videoSummary
        objectName: "x2vVideoDriveSummary"
        parent: root.nativeRightSide
        anchors.fill: parent
        z: 1000
        visible: root.visible && root.videoSelected
        color: Constants.popupBackgroundColor
        // Block the covered photo mode's click handler.
        MouseArea { anchors.fill: parent }
        Text {
            width: parent.width; height: root.popup.headerAreaHeight
            text: "录像"; color: "white"; font.pixelSize: 32; font.weight: Font.Medium
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        }
        Column {
            x: 24; y: root.popup.headerAreaHeight + 20; width: parent.width - 48
            Repeater {
                model: [
                    {label: "格式", value: root.videoProfile ? root.videoProfile.format : "—"},
                    {label: "分辨率", value: root.videoProfile ? root.videoProfile.width + " × " + root.videoProfile.height : "—"},
                    {label: "帧率", value: root.videoProfile ? root.videoProfile.fps + " fps" : "—"}
                ]
                delegate: Item {
                    required property var modelData
                    width: parent.width; height: 110
                    Text { y: 8; text: parent.modelData.label; color: "#AAAAAA"; font.pixelSize: 25 }
                    Text { y: 45; text: parent.modelData.value; color: "white"; font.pixelSize: 32 }
                }
            }
        }
    }
    delegate: FocusScope {
        required property int index
        required property var modelData
        width: root.cellWidth; height: root.cellHeight
        focus: GridView.isCurrentItem
        Buttons.FramedImage {
            id: icon
            objectName: modelData.video ? "x2vSelectVideo" : "x2vNativeDrive" + index
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width; highlightWidth: 121.6; highlightHeight: 89.6
            text: modelData.video ? "录像" : qsTranslate("DriveModes", modelData.item.iconText)
            source: modelData.video ? Qt.resolvedUrl("assets/x2v_drive_video.png") :
                (modelData.item.writable ? modelData.item.icon : modelData.item.iconDisabled)
            textPixelSize: 28.8; textSideMargin: 0; textTopMargin: 9.6
            textWrapping: Text.WordWrap
            forceFrameOutline: root.currentIndex === index
            forceBoldText: root.currentIndex === index
            selectable: root.isIndexSelectable(index); acceptKeys: false
            onPressed: { root.forceActiveFocus(); root.select(index, root.currentIndex === index); }
            Binding { target: icon.image; property: "sourceSize"; value: Qt.size(83, 83); when: modelData.video; restoreMode: Binding.RestoreBindingOrValue }
            Binding { target: icon.image; property: "width"; value: 83; when: modelData.video; restoreMode: Binding.RestoreBindingOrValue }
            Binding { target: icon.image; property: "height"; value: 83; when: modelData.video; restoreMode: Binding.RestoreBindingOrValue }
        }
    }
    Keys.onPressed: event => {
        event.accepted = false;
        if (MKeys.pressedFnListAcc([KeyFn.Afd, KeyFn.Square], event)) root.settings();
        else if (MKeys.pressedFnAcc(KeyFn.PopAccept, event)) root.select(root.currentIndex, true);
        else if (MKeys.pressedFnAcc(KeyFn.JstkUp, event)) root.moveUp();
        else if (MKeys.pressedFnAcc(KeyFn.JstkDown, event)) root.moveDown();
        else if (MKeys.pressedFnListAcc([KeyFn.Up, KeyFn.Left], event)) root.moveLeft();
        else if (MKeys.pressedFnListAcc([KeyFn.Down, KeyFn.Right], event)) root.moveRight();
    }
    Component.onCompleted: attach()
}
