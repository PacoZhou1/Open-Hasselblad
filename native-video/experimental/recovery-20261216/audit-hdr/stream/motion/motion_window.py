"""In-memory C6 -> continuous dual-plane consumer. No producer or camera actions."""
from pathlib import Path

HERE=Path(__file__).resolve().parent


def one(s,old,new):
    if s.count(old)!=1:
        raise ValueError('C6 anchor: '+repr(old))
    return s.replace(old,new)


def controller(s):
    s=one(s,'readonly property bool current: !!job && matches(job)',
          'readonly property bool current: !!job && sameClip(job)')
    s=one(s,'!!view && view.ready && view.visible && view.swaps>0',
          '!!view && view.ready && view.visible && view.swaps>0 && view.frontReady')
    i=s.index('    function matches(v)')
    j=s.index('    function note(event)',i)
    k=s.index('    function offer(v)',j)
    m=s.index('    function prepare()',k)
    s=s[:i]+s[j:k]+(HERE/'Offer.inc').read_text()+s[m:]
    return s


def main(s):
    return one(s,'playbackController.active && playbackController.ready && !playbackController.error &&',
        '''playbackController.active && !playbackController.error && playbackController.fresh &&
            (playbackController.ready || ["pause","resume","seek"].indexOf(playbackController.pendingOp)>=0) &&''')


def shape(s):
    return one(s,'v.width===972 && v.height===728 &&','''((v.motion===true && v.phase==="playing" &&
          v.width===486 && v.height===364) ||
         (v.motion!==true && (v.phase==="paused" || v.phase==="ended") &&
          v.width===972 && v.height===728)) &&''')


def assets():
    return {'MotionPair.qml':(HERE/'MotionPair.qml').read_bytes()}


def surface(s):
    s=one(s,'    readonly property string prefix: "file:///tmp/x2v-prr-hdr/"\n','')
    s=one(s,'control.usable && (ready || (!swaps && imagesOK)) &&','control.usable &&')
    i=s.index('    readonly property bool loaded:')
    j=s.index('    readonly property bool invalidated:',i)
    s=s[:i]+(HERE/'Queue.inc').read_text()+s[j:]
    s=one(s,'!retired && loaded && !failed && lut.Window.window===surface',
          '!retired && (loaded || (!!control && control.owned)) && !failed && lut.Window.window===surface')
    s=one(s,'    Component.onCompleted: Qt.callLater(changed)',
             '''    Component.onCompleted: {
        queuePair(snap);
        Qt.callLater(changed);
    }
    onRetiredChanged: if(retired) markMotion("retired")''')
    s=one(s,'        ++swaps;', '''        if (!fresh || !front || (snap.motion===true && Date.now()-front.accepted>180)) return;
        ++swaps;
        presented();''')
    s=one(s,'            if (control.diagnostic) grab.restart();','')
    s=one(s,'    Component.onDestruction: if(producer && snap) producer.releaseHdr(snap.serial)\n','')
    i=s.index('        Image {',s.index('        id: imageLayer'))
    j=s.index('        Stock.HblImageShader {',i)
    s=s[:i]+s[j:]
    s=one(s,'visible: surface.ready','visible: surface.ready && surface.fresh')
    i=s.index('    Timer {\n        id: grab')
    s=s[:i]+'}\n'
    return one(s,'                grab.stop();','').replace('age.stop(); grab.stop();','age.stop();')


def build(name,c6bytes):
    fn={'C2HdrWindow.qml':controller,'C2Surface.qml':surface,'StreamPair.js':shape,'main.qml':main}
    return fn[name](c6bytes.decode('utf-8')).encode('utf-8')
