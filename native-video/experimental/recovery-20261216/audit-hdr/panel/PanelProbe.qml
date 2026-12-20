import QtQuick
import QtQuick.Window
import com.hasselblad.constants
import "PanelPair.js" as Pair

Item {
    id: probe
    objectName: "x2vHdrProbe"
    property var browser: null
    property bool photoPage: false
    readonly property string folder: "file:///tmp/x2v-hdr-probe/"
    readonly property var vm: browser ? browser.viewModel : null
    readonly property var model: vm ? vm.currentItemModel : null
    property var media: null
    property var preview: null
    property var panel: null
    property var lut: null
    property var plate: null
    property var pair: null
    property var request: null
    property int token: 0
    property bool opened: false
    readonly property bool available: permitted && !!pair && !opened && !plate && !request
    property bool sent: false
    property int tries: 0
    readonly property bool validList: visible && photoPage && !!browser && browser.visible &&
                                      browser.state === "list" && !!vm && vm.mainState === "list" &&
                                      vm.screenEVF === false && !vm.zoomed && !vm.swipingControlScreen &&
                                      !vm.disableHdr && !vm.disableLut && !vm.renderGainmap &&
                                      !!model && !vm.isCurrentItemVideoFile
    readonly property bool requested: Constants.hdrRendering === true
    readonly property real headroom: Constants.panelHeadRoom
    readonly property string activeLut: String(Constants.hdrFullsizeLut || "")
    readonly property bool permitted: validList && requested && headroom>0 && isFinite(headroom) &&
                                      !!media && media.visible && !media.moving && !media.flicking &&
                                      !!preview && preview.visible && preview.ready && preview.valid &&
                                      preview.itemModel === model && !!panel && panel.visible &&
                                      panel.visibility === Window.FullScreen && panel.title === "playback" &&
                                      panel !== Window.window && !!panel.contentItem && !!lut &&
                                      lut.Window.window === panel && lut.status === Image.Ready &&
                                      lut.hasRetainedContent && lut.width>0 &&
                                      activeLut.indexOf("image://lutstore/")===0 &&
                                      String(lut.source)===activeLut &&
                                      String(Constants.imageFragmentShaderFilename)==="qrc:/shaders/photo.frag.qsb"
    property string lastLogKey: ""
    function note(event) {
        var obj={event:event,t:Date.now(),epoch:token,serial:pair?pair.serial:0,
                 frameIndex:pair?pair.frameIndex:-1,requested:requested,
                 photoPage:photoPage,list:validList,photoHdr:!!model && !!model.isHdr,
                 available:available,opened:opened,presented:!!plate && plate.presented,
                 panelVisible:!!panel && panel.visible,evf:!!vm && !!vm.screenEVF,
                 preview:!!preview && preview.ready && preview.valid,
                 title:panel?panel.title:"",width:panel?panel.width:0,height:panel?panel.height:0,
                 lut:!!lut && lut.hasRetainedContent && lut.status===Image.Ready,
                 lutMatches:!!lut && String(lut.source)===activeLut,
                 sameWindow:!!plate && plate.windowMatch,headroom:headroom,permitted:permitted,
                 shader:plate?plate.shaderState:-1};
        console.info("X2V_HDR_PANEL",JSON.stringify(obj));
    }
    // Search only the existing visual subtree. QML Window is a non-visual
    // resource of FlickablePreview, so it is located through Item.data.
    function visual(host,name) {
        if (!host) return null;
        var todo=[host], next=0;
        while (next<todo.length && next<768) {
            var item=todo[next++];
            if (!item) continue;
            if (item.objectName===name) return item;
            var children=item.children;
            if (children) for (var i=0;i<children.length;i++) todo.push(children[i]);
        }
        return null;
    }
    function locate() {
        if (opened || !validList) return;
        media = visual(browser,"BrowseView_media_list");
        preview = visual(media,"FlickablePreview_root");
        var win=null;
        if (preview) {
            var items=preview.data;
            for (var i=0;i<items.length;i++)
                if (items[i] && items[i].objectName==="fullWindow" &&
                    items[i].title==="playback" && items[i].contentItem) {
                    if (win) { win=null; break; }
                    win=items[i];
                }
        }
        panel=win;
        lut=panel ? visual(panel.contentItem,"fullWindow_hdrLut") : null;
        var key=[!!media,!!preview,!!panel,!!lut,permitted].join("/");
        if (key!==lastLogKey) { lastLogKey=key; note("discovery"); }
        if (permitted && !sent) readPair();
    }
    function readPair() {
        if (!permitted || sent || request || opened) return;
        sent=true;
        var current=token;
        var xhr=new XMLHttpRequest();
        request=xhr;
        xhr.onreadystatechange=function() {
            if (xhr.readyState!==4 || current!==probe.token || probe.request!==xhr) return;
            xhr.onreadystatechange=null;
            probe.request=null;
            if (!probe.permitted) return;
            probe.pair=(xhr.status===0 || xhr.status===200) ? Pair.parse(xhr.responseText) : null;
            probe.note(probe.pair ? "pair-available" : "no-pair");
        };
        try { xhr.open("GET",folder+"ready.json"); xhr.send(); }
        catch(e) { xhr.onreadystatechange=null; request=null; note("manifest-error"); }
    }
    Timer {
        interval: 220
        running: probe.validList && !probe.opened && (!probe.panel || !probe.lut) && probe.tries<16
        repeat: true
        onTriggered: { ++probe.tries; probe.locate(); }
    }
    Component { id: frameFactory; PanelFrame {} }
    function open() {
        if (!available) return false;
        ++token;
        opened=true;
        note("opening");
        plate=frameFactory.createObject(panel.contentItem,
                {owner:probe,pair:pair,folder:folder,table:lut,targetWindow:panel,ticket:token});
        if (!plate) { close("create-failed"); return false; }
        loadDeadline.restart();
        return true;
    }
    function didSwap(t) {
        if (!opened || !permitted || t!==token || !plate || !plate.showing) return;
        loadDeadline.stop();
        lease.restart();
        note("swap");
    }
    function close(reason) {
        if (!opened && !plate && !request) return;
        note("close-"+reason);
        ++token;
        opened=false;
        loadDeadline.stop();
        lease.stop();
        if (request) {
            var old=request;
            request=null;
            old.onreadystatechange=null;
            old.abort();
        }
        if (plate) {
            var frame=plate;
            plate=null;
            frame.retired=true;
            frame.destroy();
            if (panel && panel.visible) panel.requestUpdate();
        }
        note("released");
    }
    Timer { id: loadDeadline; interval: 2200; onTriggered: probe.close("not-presented") }
    Timer { id: lease; interval: 10000; onTriggered: probe.close("timeout") }
    function reset(reason) {
        close(reason);
        pair=null;
        sent=false;
        tries=0;
        lastLogKey="";
        if (validList) Qt.callLater(locate);
    }
    onPermittedChanged: {
        if (!permitted) reset("eligibility");
        else Qt.callLater(readPair);
    }
    onValidListChanged: reset("page")
    onModelChanged: reset("model")
    onBrowserChanged: reset("browser")
    onActiveLutChanged: if (opened) close("lut-changed")
    onHeadroomChanged: if (opened) close("headroom-changed")
    Component.onCompleted: Qt.callLater(locate)
    Component.onDestruction: close("unload")
    MouseArea {
        anchors.fill: parent
        enabled: probe.opened
        onClicked: probe.close("tap")
    }
    Rectangle {
        objectName: "x2vHdrPreviewButton"
        width: 124; height: 52; radius: 26
        anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.rightMargin: 42; anchors.bottomMargin: 108
        visible: probe.permitted && !!probe.pair
        color: action.pressed ? "#ce555555" : "#bd111111"
        Text {
            anchors.centerIn: parent
            text: probe.opened ? "返回" : "HDR 试映"
            font.pixelSize: 21; color: "white"
        }
        MouseArea {
            id: action
            anchors.fill: parent
            onClicked: { if (probe.opened) probe.close("return"); else probe.open(); }
        }
    }
}
