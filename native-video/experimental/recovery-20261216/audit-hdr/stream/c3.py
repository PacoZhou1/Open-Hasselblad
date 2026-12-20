"""C3: add an invalidated-LUT warmup path to the frozen C2 payload, in memory."""

def swap(s, old, new):
    if s.count(old) != 1:
        raise ValueError('C2 source drift: '+repr(old))
    return s.replace(old,new)


def controller(s):
    s=swap(s, '        if (!view.ready) return;', '''        if (!view.ready && !view.canWarm) return;
        if (!view.ready) view.assets("warm-invalidated");
        else view.assets("already-loaded");''')
    s=swap(s,'        if (view) view.requestUpdate();','''        if (view && view.ready) view.requestUpdate();''')
    s=swap(s,'        note("leave-"+reason);','''        if (view) view.assets("leave-"+reason);
        note("leave-"+reason);''')
    s=swap(s,'    onCurrentChanged: if(job && !current) leave("timeline")','''    // current immediately drops window visibility and restores the SDR layer.
    // Do not clear job while evaluating its own binding.
    function checkTimeline() { if (job && !current) leave("timeline"); }
    onCurrentChanged: if(job && !current) Qt.callLater(checkTimeline)''')
    s=swap(s, '    function reportRestore() { note("restored"); }','''    function reportRestore() {
        note("restored");
        if (mainContent && mainContent.x2vBrowseWanted && !mainContent.x2vBrowseLoaded && !fenced)
            verifyRestore.restart();
    }
    Timer {
        id: verifyRestore
        interval: 1800
        onTriggered: if(!lane.fenced) lane.note("restore-check")
    }
    Connections {
        target: lane.mainContent
        enabled: verifyRestore.running
        function onX2vBrowseLoadedChanged() {
            if (verifyRestore.running && !lane.fenced && lane.mainContent && lane.mainContent.x2vBrowseLoaded) {
                verifyRestore.stop();
                lane.note("restore-loaded");
            }
        }
    }''')
    return swap(s,'        ++gateEpoch;', '        verifyRestore.stop();\n        ++gateEpoch;')


def surface(s):
    i=s.index('    readonly property bool ready:')
    j=s.index('    onAfterAnimating:',i)
    s=s[:i]+'''    readonly property bool invalidated: String(Constants.hdrFullsizeLut)===String(Constants.lutInvalidated)
        && String(Constants.lutInvalidated)!==String(Constants.lutNone)
    readonly property bool imagesOK: !retired && loaded && !failed && lut.Window.window===surface &&
        Constants.panelHeadRoom>0 && String(Constants.imageFragmentShaderFilename)==="qrc:/shaders/photo.frag.qsb"
    readonly property bool ready: imagesOK && lut.hasRetainedContent && lut.status===Image.Ready &&
        lut.width>0 && String(lut.source)===String(Constants.hdrFullsizeLut) &&
        String(lut.source).indexOf("image://lutstore/")===0
    readonly property bool canWarm: imagesOK && invalidated && !lut.hasRetainedContent &&
        lut.status===Image.Null && String(lut.source)===""
    function assets(why) {
        if (retired || !snap) return;
        console.info("X2V_C3_ASSETS", JSON.stringify({
            event:why,t:Date.now(),serial:snap.serial,elapsed:Date.now()-started,
            base:base.status,gain:gain.status,lut:lut.status,
            enums:[Image.Null,Image.Ready,Image.Loading,Image.Error],
            baseWH:[base.sourceSize.width,base.sourceSize.height],
            gainWH:[gain.sourceSize.width,gain.sourceSize.height],
            lutWH:[lut.width,lut.height],lutUrl:String(lut.source),
            wanted:String(Constants.hdrFullsizeLut),invalidated:invalidated,
            none:String(Constants.hdrFullsizeLut)===String(Constants.lutNone),
            retained:lut.hasRetainedContent,sameWindow:lut.Window.window===surface,
            shader:String(effect.fragmentShader),status:effect.status,requested:Constants.hdrRendering,
            headroom:Constants.panelHeadRoom,imagesOK:imagesOK,canWarm:canWarm,ready:ready,failed:failed
        }));
    }
    function changed() {
        if (retired || !control || control.view!==surface) return;
        assets("change");
        if (failed || (control.owned && (swaps>0 || !imagesOK) && !ready)) {
            control.leave("resource-loss"); return;
        }
        if ((ready || canWarm) && !control.owned) control.acquire();
        if (control.owned && ready) requestUpdate();
    }
    readonly property string assetKey: [base.status,gain.status,lut.status,lut.source,
        Constants.hdrFullsizeLut,lut.width,lut.hasRetainedContent,effect.status,ready,failed,canWarm].join("/")
    onAssetKeyChanged: Qt.callLater(changed)
    Component.onCompleted: Qt.callLater(changed)
'''+s[j:]
    return s


def build(name,blob):
    if name=='StreamPair.js':
        return blob
    fn={'C2HdrWindow.qml':controller,'C2Surface.qml':surface}[name]
    return fn(blob.decode('utf8')).replace('X2V_C2_','X2V_C3_').encode('utf8')
