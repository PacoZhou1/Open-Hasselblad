"""Run the candidate decision code with fake OEM properties and no USB or file writes."""
import os,sys,tempfile,shutil
from pathlib import Path
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software')
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
HERE=Path(__file__).resolve().parent

def check(ui):
    app=QGuiApplication([])
    source=(ui/'main.qml').read_text()
    part=(HERE/'auto.inc').read_text()
    assert source.count(part)==1 and source.count('root.checkPhocus(v);')==1
    assert part.count('.doAckError()')==1 and 'doExportStorageToPc' not in part
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        shutil.copyfile(ui/'UsbPolicy.js',d/'UsbPolicy.js')
        wrapped=part.replace('FocusProxy.ErrorControl','root.errorVM').replace('FocusProxy.Storage','root.storage').replace('HblmTypes.E_ErrorCode_UsbConnected','40')
        head='''import QtQuick
import "UsbPolicy.js" as UsbPolicy
Item {
  id:root
  property int calls:0
  property int code:0
  property bool exported:false
  property bool ptp:false
  property bool formatting:false
  property bool reading:false
  property bool modal:true
  property bool fresh:true
  property bool processing:false
  property bool active:false
  property bool paused:false
  property bool transition:false
  property var pendingRecordAfterExposure:null
  QtObject { id: rec;property bool fresh:root.fresh;property bool busy:root.active || root.transition }
  QtObject { id: playbackController;property bool active:root.reading }
  QtObject { id: videoGallery;property bool visible:root.reading }
  QtObject { id: bodyKeys;property bool startCommandPending:root.processing }
  property QtObject errorVM:QtObject {
    readonly property var current_error:({CODE:root.code})
    property bool usbConnected:root.code===40
    property bool activeError:root.code!==0
    function doAckError(){ root.calls++ }
  }
  readonly property var storage:({export_storage_to_pc:exported,ptp_mode_enabled:ptp,
      format_active:formatting,remove_active:false,storage_processing_counter:0})
  function mainModel(){return {error:errorVM}}
  function stockState(){return modal ? 'usb_connected':'liveview'}
  function uiLog(a,b){}
  function poll(video,reason){
    checkPhocus({phase:active?'recording':'idle',job_kind:'',usb_hold:true,usb_packet_fresh:true,
                 usb_wait_reason:reason,mode:video?'video':'photo',session:video?'up':'down'})
  }
'''
        path=d/'Main.qml';path.write_text(head+wrapped+'\n}\n')
        view=QQuickView()
        view.setSource(QUrl.fromLocalFile(str(path)))
        root=view.rootObject()
        assert root,[e.toString() for e in view.errors()]
        def put(**fields):
            for k,v in fields.items():assert root.setProperty(k,v),k
        def expect(n,video=False,reason='none'):
            root.poll(video,reason)
            assert root.property('calls')==n, (n,root.property('calls'))
        put(autoPhocusRead=True,code=40);expect(0)
        put(code=0,autoPhocus=True);put(code=11);expect(0)
        put(code=40);expect(1);expect(1)
        put(code=0);put(code=40);expect(2,True);expect(2,True)
        for k in ['exported','ptp','formatting','reading','active','processing','transition']:
            put(code=0);put(**{k:True});put(code=40);expect(2,True)
            put(**{k:False});expect(2,True)
        put(code=0);put(code=40);expect(2,False,'remount');expect(2)
        put(code=0,fresh=False);put(code=40);expect(2)
        put(code=0,fresh=True);expect(2)
        put(code=40);expect(3)
        print('PASS: packaged Qt USB event, opt-in, other errors, reconnect, active session, storage, stale receipt')
if __name__=='__main__':check(Path(sys.argv[1]))
