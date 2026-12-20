import QtQuick
import QtQuick.Window
import com.hasselblad.constants

Window {
    id: win
    width: 1024; height: 768
    visible: true
    property alias album: browser
    property bool photo: true
    property bool hdrRequested: true
    property bool evf: false
    property bool zoom: false
    property bool held: false
    property bool grid: false
    property bool moving: false
    property bool observerOn: true
    property bool live: false
    property bool lutReady: true
    property bool alternate: false
    property bool shaderError: false
    property real h: 2
    property bool video: false
    property bool playVisible: true
    Binding { target: Constants; property:"hdrRendering"; value: win.hdrRequested }
    Binding { target: Constants; property:"panelHeadRoom"; value: win.h }
    Binding { target: Constants; property:"failure"; value: win.shaderError }
    QtObject { id: img; property bool isHdr: true }
    QtObject { id: img2; property bool isHdr: false }
    Item {
        id: browser
        objectName: "BrowseView_root"
        anchors.fill: parent
        visible: win.photo
        state: win.grid ? "grid" : "list"
        states: [ State { name:"grid" }, State { name:"list" } ]
        property QtObject viewModel: QtObject {
            property var currentItemModel: win.alternate ? img2 : img
            property string mainState: browser.state
            property bool screenEVF: win.evf
            property bool zoomed: win.zoom
            property bool swipingControlScreen: false
            property bool disableHdr: win.held
            property bool disableLut: false
            property bool renderGainmap: false
            property bool isCurrentItemVideoFile: win.video
        }
        FocusScope {
            id: media
            objectName: "BrowseView_media_list"
            property bool moving: win.moving
            property bool flicking: false
            visible: browser.state==="list"
            anchors.fill: parent
            ListView {
                anchors.fill: parent
                Item {
                    id: flick
                    objectName: "FlickablePreview_root"
                    anchors.fill: parent
                    property bool ready: true
                    property bool valid: true
                    property var itemModel: browser.viewModel.currentItemModel
                    Window {
                        id: owner
                        objectName: "fullWindow"
                        title: "playback"
                        width: 1024; height: 768
                        visibility: win.playVisible && win.hdrRequested ? Window.FullScreen : Window.Hidden
                        Item {
                            anchors.fill: parent
                            Image {
                                id: colorTable
                                objectName: "fullWindow_hdrLut"
                                visible: false
                                source: Constants.hdrFullsizeLut
                                property bool hasRetainedContent: win.lutReady && status===Image.Ready
                            }
                        }
                    }
                }
            }
        }
    }
    Loader {
        id: wrapper
        objectName: "probeLoader"
        active: win.observerOn
        anchors.fill: parent
        source: "PanelProbe.qml"
        onLoaded: {
            item.browser=browser;
            item.photoPage=Qt.binding(function(){return win.photo && !win.live;});
        }
    }
    function open() { return !!wrapper.item && wrapper.item.open(); }
    function back() { if(wrapper.item) wrapper.item.close("return"); }
}
