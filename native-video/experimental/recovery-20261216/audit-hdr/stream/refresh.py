"""Bounded native-LUT handover on a C5 payload. Never grants HBM itself."""
from c3 import swap

RULES='''    // First display requires an actual 28^3 HDR table for this panel context.
    // Stock Lut.qml uses retainWhileLoading only during a normal URL handover.
    readonly property string targetUrl: String(Constants.hdrFullsizeLut)
    readonly property bool nativeTarget: /^image:\\/\\/lutstore\\/LUT\\/3-[0-9]+$/.test(targetUrl)
    readonly property bool inContext: imagesOK && !invalidated && nativeTarget &&
        lut.width===28 && lut.height===28 && lut.hasRetainedContent && lut.retainWhileLoading
    readonly property bool tableReady: inContext && lut.status===Image.Ready &&
        String(lut.source)===targetUrl
    property string landedUrl: ""
    property double landedHead: -1
    // Qt can notify source before status. Both Ready -> Loading and the
    // inverse transition retain content; only tableReady may attest a swap.
    readonly property bool retaining: inContext && landedUrl!=="" && !!control && control.owned &&
        Constants.hdrRendering && (lut.status===Image.Loading || lut.status===Image.Ready)
    readonly property bool ready: tableReady || retaining
    function refreshLog(why) {
        if (!retired && snap) console.info("X2V_HDR_REFRESH",JSON.stringify({
            event:why,t:Date.now(),serial:snap.serial,frame:snap.frameIndex,
            previous:landedUrl,wanted:targetUrl,lut:lut.status,retained:lut.hasRetainedContent,
            ready:tableReady,headroom:Constants.panelHeadRoom,weight:effect.weight,
            previousHead:landedHead,swaps:swaps,visible:visible,
            hostFocus:!!hostWindow && !!hostWindow.activeFocusItem
        }));
    }
    Timer {
        id: handover
        interval: 500
        onTriggered: {
            if(surface.retired || !surface.control || !surface.control.owned ||
                surface.control.view!==surface) return;
            surface.refreshLog("timeout");
            surface.control.leave("lut-timeout");
        }
    }
'''

def build(name,c5bytes):
    if name in ('C2HdrWindow.qml','StreamPair.js'):
        return c5bytes
    assert name=='C2Surface.qml'
    s=c5bytes.decode('utf-8')
    start=s.index('    readonly property bool ready: imagesOK && !invalidated')
    end=s.index('    readonly property bool noTableYet:',start)
    s=s[:start]+RULES+s[end:]
    s=swap(s,'        if (control.owned && ready) requestUpdate();','''        if (control.owned && ready) {
            if (landedUrl!=="" && (!tableReady || targetUrl!==landedUrl) && !handover.running) {
                refreshLog("retain");
                grab.stop();
                handover.start();
            }
            if (tableReady) requestUpdate();
        }''')
    s=swap(s,'effect.status,ready,failed,canWarm].join("/")',
           'effect.status,ready,failed,canWarm,tableReady,Constants.panelHeadRoom].join("/")')
    s=swap(s,'        if (retired || !visible || !ready || !control || !control.showing) return;',
           '''        if (retired || !visible || !tableReady || !control || !control.owned ||
            !control.usable || !Constants.hdrRendering || control.view!==surface) return;''')
    s=swap(s,'        if (swaps===1) {','''        if (handover.running || targetUrl!==landedUrl || landedHead!==Constants.panelHeadRoom) {
            handover.stop();
            refreshLog(landedUrl!==""?"updated-swap":"initial-swap");
            landedUrl=targetUrl;
            landedHead=Constants.panelHeadRoom;
            if (control.diagnostic) grab.restart();
        }
        if (swaps===1) {''')
    s=swap(s,'            if (control.diagnostic) grab.restart();\n        }\n    }\n    onClosing:',
           '        }\n    }\n    onClosing:')
    s=swap(s,'            var serial=surface.snap.serial;', '''            if (!surface.tableReady || surface.targetUrl!==surface.landedUrl ||
                surface.landedHead!==Constants.panelHeadRoom) return;
            var proof=surface.landedUrl;
            var h=surface.landedHead;
            var serial=surface.snap.serial;''')
    s=swap(s,'                console.info("X2V_C4_READ",serial,out.saveToFile(path));','''                if (!surface.tableReady || surface.targetUrl!==proof || Constants.panelHeadRoom!==h) return;
                surface.refreshLog("grab-ready");
                console.info("X2V_C4_READ",serial,out.saveToFile(path));''')
    return s.encode('utf-8')
