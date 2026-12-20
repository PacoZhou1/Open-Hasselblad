"""Exercise the packaged QML preference, body routing, and photo receipt path offscreen."""
import os,sys,json,tempfile,time,re,hashlib
from pathlib import Path
from drive_six import HERE
os.environ.update(QML_XHR_ALLOW_FILE_READ='1',QML_XHR_ALLOW_FILE_WRITE='1',QT_QPA_PLATFORM='offscreen',
                  QT_QUICK_BACKEND='software',QML_DISABLE_DISK_CACHE='1')
from test_drive import content,W
from PySide6.QtGui import QGuiApplication
from PySide6.QtCore import QUrl,qInstallMessageHandler,QCoreApplication,QEvent
from PySide6.QtTest import QTest
from PySide6.QtQml import QQmlApplicationEngine

def portion(s,start,end):return s[s.index(start):s.index(end,s.index(start))]
def setup(pack,folder):
    s=pack['main.qml'].decode()
    h=portion(s,'    QtObject {\n        id: sixPrefs','    property bool sixAvailable: false')
    h+=portion(s,'    property bool sixAvailable: false','    Item {\n        z: 100003')
    h=h.replace('FocusProxy.Camera','cam').replace('FocusProxy.System','sysModel').replace('FocusProxy.Storage','storage')
    for key,n in dict(E_DriveModes_SelfTimer=2,E_CameraKeyOption_Override=3,
                      E_SessionOptions_KeepSession=1,E_SystemState_Active=1,E_FocusModes_Man=8).items():
        h=h.replace('HblmTypes.'+key,str(n))
    h=h.replace("file:///blackbox/x2v-native-20261011/product/",folder.as_uri()+"/")
    assert 'file:///blackbox/' not in h and 'FocusProxy.' not in h
    h=h.replace('    property bool sixAvailable: false','    property bool sixAvailable: true')
    h=h.replace('    property bool stillReady: false','    property bool stillReady: true')
    k=pack['BodyKeys.qml'].decode()
    keys=portion(k,'    function isFullPressKey','    function isZoomEvent')
    (folder/'SixDrive.qml').write_bytes(pack['SixDrive.qml'])
    host='''import QtQuick
Item {
    id:root
    property int initialDrive:0
    property bool settingsOpen:false
    property bool isUsbQuestion:false
    property int groups:0
    property int afStarted:0
    property int afEnded:0
    property string page:"liveview"
    property int inputRoute: cam.forward_input_events
    property int guardDrive:cam.drive_mode
    property bool usable:sixDrive.ready
    property bool preference:sixDrive.readyPreference
    property bool chosen:sixDrive.selected
    property bool pending:sixDrive.committing
    property bool half:sixDrive.halfHeld
    property int debugFlags:0
    property bool busy:false
    property bool simulatePower:true
    property int focusMode:4
    property int msgCount:0
    property bool pendingAF:false
    property bool resultWaiting:sixWaiting
    function stockState(){return page}
    function uiLog(x,y){++msgCount;}
    function select(){return sixDrive.select()}
    function leave(){return sixDrive.leave(true)}
    function writeCmd(name){
        if(name!=="still_six_drive") throw Error("wrong capture command")
        ++groups;return "test-"+groups;
    }
    function key(code,down,repeat){
        var e={key:code,accepted:false,isAutoRepeat:repeat};
        return consumeSixKey(e,!down) && e.accepted;
    }
    function finish(t,rc) {
        reviewSix({six_available:true,job_kind:"",photo_ready:true,boot_pending:0,
                   six_ticket:t,six_stage:"done",six_rc:rc})
    }
    QtObject { id:rec;property bool busy:root.busy;property bool fresh:true;property bool usbHold:root.isUsbQuestion
       property string mode:"photo"; property string session:"down"; property bool bootPending:false }
    QtObject { id:recorder;property bool videoMode:false;function setVideoMode(v){videoMode=v} }
    QtObject { id:cam;property int drive_mode:root.initialDrive;property int forward_input_events:0
       property int focus_mode:root.focusMode;property int enabled_drive_modes:255
       property bool find_focus_extended_active:root.pendingAF;property bool find_focus_active:false
       property bool do_exposure_active:false;property bool stop_session_active:false
       property int exposures_processing_counter:0 }
    QtObject { id:sysModel; property int system_state:root.simulatePower?1:0;property int debug_options:root.debugFlags }
    QtObject { id:storage;property int external_card_status:2 }
    QtObject { id:videoGallery;property bool visible:false }
    QtObject { id:modeTransition;property bool active:false }
    QtObject { id:drive;property bool driveVisible:false }
    QtObject { id:experimentalUiLoader;property var item:null }
    QtObject { id:liveviewLoader;property var item:root }
    QtObject { id:mainContentLoader;property var item:root }
    function returnFromVideoMenu() {if(page!=="main_menu")return false; page="liveview";return true;}
    property var viewModel:root
    function doFindFocusExtended(flags) {++afStarted}
    function doStop_session() {++afEnded}
    QtObject { id:bodyKeys
''' +keys+ '\n    }\n' +h + '\n}'
    (folder/'main.qml').write_text(host)

def test(pkg,rel,work):
    setup(pkg,work)
    msgs=[]
    def report(t,c,s):msgs.append(s)
    qInstallMessageHandler(report)
    keep=[]
    def wait(fn,ms=650):
        end=time.monotonic()+ms/1000
        while not fn() and time.monotonic()<end:QTest.qWait(12)
        assert fn(),msgs[-6:]
    def boot(drive):
        e=QQmlApplicationEngine()
        e.setInitialProperties({'initialDrive':drive})
        e.load(QUrl.fromLocalFile(str(work/'main.qml')))
        assert e.rootObjects(),msgs
        keep.append(e)
        r=e.rootObjects()[0]
        wait(lambda:r.property('preference'))
        return r,r.property
    def close():
        e=keep.pop()
        e.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    def full():
        assert r.key(69,True,False)
        r.key(69,True,True)
        r.key(69,True,False)
        assert r.key(69,False,False)
    pref=work/'drive-six.enabled'
    pref.write_text('0\n')
    r,v=boot(0)
    assert not v('chosen') and not r.key(69,True,False)
    assert r.select()
    wait(lambda:v('usable') and pref.read_text().strip()=='1')
    assert not v('groups')
    close()
    r,v=boot(2)
    wait(lambda:v('usable'))
    assert v('chosen') and not v('groups') and not v('resultWaiting')
    r.setProperty('page','main_menu')
    assert r.key(65,True,False) and v('page')=='liveview'
    full()
    r.key(65,False,False)
    QTest.qWait(100)
    assert not v('groups')
    assert r.key(65,True,False)
    full();r.key(65,False,False)
    wait(lambda:v('groups')==1)
    assert v('afStarted')==1 and v('afEnded')==1 and not r.leave()
    full();r.finish('wrong-ticket',0)
    QTest.qWait(60)
    assert v('resultWaiting') and v('groups')==1
    r.finish('test-1',31)
    wait(lambda:v('usable'))
    full();wait(lambda:v('groups')==2)
    r.finish('test-1',0)
    assert v('resultWaiting')
    r.finish('test-2',0)
    wait(lambda:v('usable'))
    r.setProperty('pendingAF',True)
    full();QTest.qWait(89)
    assert v('pending')
    r.setProperty('isUsbQuestion',True)
    r.setProperty('pendingAF',False)
    QTest.qWait(51)
    r.setProperty('isUsbQuestion',False);QTest.qWait(60)
    assert v('groups')==2 and r.leave()
    wait(lambda:pref.read_text().strip()=='0')
    assert v('inputRoute')==0
    close()
    r,v=boot(0)
    assert not v('chosen') and not v('groups')
    r.setProperty('debugFlags',2097152)
    assert not r.select() and v('inputRoute')==0
    close()
    assert not msgs,msgs[:5]
    result=dict(source='Qt offscreen; simulated proxy and hardware keys, real settings I/O',
                starts=3,armed_boot=True,no_auto_exposure=True,inhibited_menu_press=True,
                stale_ticket_ignored=True,requests=2,exited_to_single=True,usb_abort=True)
    (rel.parent/'drive-preference.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS',result)
if __name__=='__main__':
    app=QGuiApplication([])
    rel=W/sys.argv[1]/'release'
    with tempfile.TemporaryDirectory(dir=W)as temp:test(content(rel),rel,Path(temp))
