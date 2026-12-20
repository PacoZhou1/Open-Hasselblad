"""Exercise the shipped Qt decision with a delayed native storage answer."""
import os, tempfile, shutil
from pathlib import Path
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtCore import QUrl
from dialog import part,HERE

def run():
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        shutil.copyfile(HERE/'UsbPolicy.js',d/'UsbPolicy.js')
        sample=part().replace('FocusProxy.ErrorControl','root.nativeError').replace(
                'HblmTypes.E_ErrorCode_UsbConnected','40').replace('FocusProxy.Storage','root.disk').replace('FileRequests.write','root.post')
        qml="""import QtQuick
import "UsbPolicy.js" as UsbPolicy
Item {
    id: root
    property int code: 0
    property int uid: 0
    property int action: 1
    property int sent: 0
    property int ack: 0
    property bool playing: false
    property bool active: false
    property bool exported: false
    property bool modal: true
    property bool ok: true
    property var pendingRecordAfterExposure: null
    property QtObject nativeError: QtObject {
        readonly property var current_error: ({CODE:root.code,UID:root.uid,ACTION:root.action})
        function doAck() { root.ack++ }
    }
    readonly property var disk: ({export_storage_to_pc:exported,ptp_mode_enabled:false})
    QtObject {id: playbackController; property bool active: root.playing}
    QtObject {id: videoGallery;property bool visible:root.playing}
    QtObject {id: rec;property bool busy:root.active;property bool fresh:root.ok}
    QtObject {id: bodyKeys;property bool startCommandPending:false}
    function post(k,a,b) { root.sent++; return true }
    function uiLog(a,b) {}
    function mainModel() { return null }
    function stockState() {return modal?"usb_connected":"control_screen"}
    function step(video,reply,busyId,reason) {
        checkPhocus({mode:video?"video":"photo",session:video?"up":"down",job_kind:"",
             phase:active?"recording":"idle",photo_ready:!video,source_pid:video?9:0,
             usb_hold:!!reply,usb_packet_fresh:!!reply,usb_confirm:reply,usb_busy_id:busyId,usb_wait_reason:reason})
    }
"""
        path=d/'Main.qml';path.write_text(qml+sample+'\n}\n')
        v=QQuickView();v.setSource(QUrl.fromLocalFile(str(path)))
        r=v.rootObject()
        assert r,[e.toString() for e in v.errors()]
        def put(**kv):
            for k,w in kv.items():assert r.setProperty(k,w),k
        def step(probes,acks,reply='',block='',reason='none',video=False):
            r.step(video,reply,block,reason)
            o=(r.property('sent'),r.property('ack'))
            assert o==(probes,acks),(o,r.property('usbLastReason'))
            return r.property('usbTicket')
        put(code=40,autoPhocusRead=True);step(0,0)
        put(code=0,autoPhocus=True);put(code=11);step(0,0)
        put(code=40);t=step(1,0);assert t
        step(1,0,'bad');step(1,1,t);step(1,1,t)
        put(uid=1,playing=True);step(1,1,t);put(playing=False);step(1,1,t)
        put(uid=2);t2=step(2,1);step(2,1,'0',t2);step(2,1,t2)
        put(uid=3,exported=True);step(2,1);put(exported=False);step(2,1)
        put(code=0);put(code=40,uid=4);t3=step(3,1,video=True)
        step(3,2,t3,video=True)
        put(uid=5,active=True);step(3,2);put(active=False);step(3,2)
        put(uid=6,modal=False);step(3,2);put(modal=True,ok=False);step(3,2)
        put(ok=True);t4=step(4,2);step(4,2,t4,reason='remount');step(4,2,t4)
        print('PASS Qt prompt, matching receipt, one acknowledgement, photo/video, reconnect, stale, busy, remount')
if __name__=='__main__':run()
