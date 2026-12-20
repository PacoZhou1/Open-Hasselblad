"""QA overlay meter only. Production controls still use their own port."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent

def patch(k,s,one):
    if k=='main.qml':
        s=one(s,'    PrrFrameSurface {\n        id: rgbSurface',
              (HERE/'display_meter.inc').read_text()+'''    PrrFrameSurface {
        id: rgbSurface
        frameFile:root.testPrr?"/tmp/x2v-qa-play/frame.ppm":"/tmp/x2v-play/frame.ppm"''')
        s=one(s,'playerBase: "http://127.0.0.1:18763"',
              'playerBase: root.testPrr?"http://127.0.0.1:18764":"http://127.0.0.1:18763"')
        s=one(s,'isoWb: root.isoWbShown, events: uiEvents','meter:root.meter(), isoWb: root.isoWbShown, events: uiEvents')
        s=one(s,'if (img === (front ? prrA : prrB) && img.status === Image.Ready) front = img === prrB ? 1 : 0;',r'''if (img === (front ? prrA : prrB) && img.status === Image.Ready) {
                            front = img === prrB ? 1 : 0;
                            if (root.testPrr) {
                                ++root.testLoaded
                                root.testLatest=Number(String(img.source).split("?").pop())
                            }
                        }
                        if(img.status===Image.Error && root.testPrr)++root.testImageErrors''')
        mark='                else if (cmd === "gallery")'
        return one(s,mark,'''                else if (/^qaplay[01]$/.test(cmd)) root.playTest(cmd==="qaplay1");
                else if (cmd==="qastop" && root.testPrr) {
                    playbackController.stop();videoGallery.visible=false
                }
                else if (cmd==="qaleave" && !playbackController.active) {
                    videoGallery.visible=false;root.testPrr=false
                }
'''+mark)
    if k in ['PrrFrameSurface.qml','VideoPlaybackControls.qml']:
        import adapt
        return (adapt.surface if k=='PrrFrameSurface.qml' else adapt.controls)(s)
    return s
