"""Make an isolated source-only overlay delta, never a device package."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
OUT=ROOT/'local-verification/recovery-20261216/audit-hdr/b5-panel'
B5=ROOT/'local-verification/recovery-20261216/20261216b5/release'
PIN='a6ade0514625df88634953501365e6e229f59fb5888987a408d3336adf930111'
GUI='/blackbox/x2v-native-20261011/gui-startup-20261216b5'
COMPONENTS=('PanelProbe.qml','PanelFrame.qml','PanelPair.js')
DIAGNOSTIC='''
                else if (/^hdr(Album|Refresh|Once|Back|Status)[0-9]{1,9}$/.test(cmd)) {
                    var content=mainContentLoader.item;
                    var accepted=!!content && content.x2vHdrAction(cmd.replace(/[0-9]+$/, ""));
                    root.uiLog("hdr_action", {cmd:cmd,ok:accepted,screen:root.stockState()});
                }'''
LOADER='''
    property bool x2vPhotoAvailable: false
    function x2vOpenPhotoAlbum() {
        if (!root.x2vPhotoAvailable || !root.visible || root.state !== "liveview" ||
            mainViewModel.screenEVF || !mainViewModel.showWindow) return false;
        mainViewModel.toggle_screen("browse_view", {});
        return true;
    }
    function x2vHdrPreviewOnce() { return !!hdrLayer.item && hdrLayer.item.open(); }
    function x2vHdrReturn() { if (hdrLayer.item) hdrLayer.item.close("return"); }
    function x2vHdrAction(name) {
        if (name==="hdrAlbum") return x2vOpenPhotoAlbum();
        if (!hdrLayer.item) return false;
        if (name==="hdrBack") { x2vHdrReturn(); return true; }
        if (name==="hdrStatus") { hdrLayer.item.note("status"); return true; }
        if (name==="hdrRefresh" && !hdrLayer.item.opened) {
            hdrLayer.item.reset("refresh");
            return true;
        }
        return name==="hdrOnce" && x2vHdrPreviewOnce();
    }
    Loader {
        id: hdrLayer
        objectName: "x2vHdrProbeLoader"
        z: 1024
        anchors.fill: parent
        active: root.x2vPhotoAvailable && root.visible && root.state === "browse_view" &&
                media_browse_loader.visible && !!media_browse_loader.item &&
                !mainViewModel.screenEVF &&
                mainViewModel.liveview.screenStatus !== HblmTypes.E_ScreenStatus_Fading &&
                mainViewModel.liveview.screenStatus !== HblmTypes.E_ScreenStatus_Off
        source: "PanelProbe.qml"
        onLoaded: {
            item.browser=Qt.binding(function(){return media_browse_loader.item;});
            item.photoPage=Qt.binding(function(){return hdrLayer.active;});
        }
    }
'''


def digest(b):
    return hashlib.sha256(b).hexdigest()


def baseline():
    m=json.loads((B5/'manifest.json').read_text())
    p=B5/m['package']
    assert digest(p.read_bytes())==m['sha256']==PIN
    with tarfile.open(p) as t:
        src={name:t.extractfile('payload'+GUI+'/'+name).read() for name in ('main.qml','X2VMainContent.qml')}
    assert all(digest(b)==m['files'][GUI+'/'+name] for name,b in src.items())
    return src


def changes(original):
    # Require exact B5. Return changes as data; no replacements on disk.
    assert original==baseline()
    a=original['main.qml'].decode()
    tag='mainContentLoader.setSource("X2VMainContent.qml", {liveviewLoader: liveviewLoader, videoKeyHandler:root.consumeVideoKey,'
    assert a.count(tag)==1
    a=a.replace(tag,tag+'''
                x2vPhotoAvailable:Qt.binding(function(){
                    return !recorder.videoMode && !modeTransition.active && !videoGallery.visible &&
                           !root.settingsOpen && !root.shutterAwait && !root.sixWaiting &&
                           recorder.phase!=="recording" && recorder.phase!=="finalizing" &&
                           FocusProxy.Gui.popup_state === HblmTypes.E_GuiPopupState_None;
                }),''')
    marker='\n                else if (cmd === "gallery")'
    assert a.count(marker)==1
    a=a.replace(marker,DIAGNOSTIC+marker)
    b=original['X2VMainContent.qml'].decode()
    tag='    ActiveFocusDebug {\n        id: active_focus_debug'
    assert b.count(tag)==1
    b=b.replace(tag,LOADER+'\n'+tag)
    return {'main.qml':a.encode(),'X2VMainContent.qml':b.encode(),
            **{p:(HERE/p).read_bytes() for p in COMPONENTS}}


def compile_delta():
    OUT.mkdir(parents=True,exist_ok=True)
    src=baseline()
    changed=changes(src)
    compiler=next((ROOT/'.venv/lib').glob('python*/site-packages/PySide6/Qt/libexec/qmlcachegen'))
    result=dict(scope='Offline source delta only. No binary, factory resources, service or settings changes.',
                base_sha=PIN,path=GUI,files={})
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        d=Path(d)
        for k,b in changed.items():
            f=d/k
            f.write_bytes(b)
            out=d/(k+'c')
            subprocess.run([compiler,'--only-bytecode','-o',out,f],check=True,
                           env=dict(os.environ,TMPDIR=str(d)))
            result['files'][k]=dict(before=digest(src[k]) if k in src else None,
                                    after=digest(b),bytecode=out.stat().st_size)
    (OUT/'delta.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)


if __name__=='__main__':
    compile_delta()
