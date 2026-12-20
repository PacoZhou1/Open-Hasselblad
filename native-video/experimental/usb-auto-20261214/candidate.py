"""Apply only the opt-in USB chooser action to the verified 14h GUI copy."""
from pathlib import Path
import json,shutil,sys,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SOURCE=ROOT/'local-verification/af-drive-20261214/20261214h'
OUT=ROOT/'local-verification/remaining-20261214/usb'
def one(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
def photo_observer(supervisor):
    observer=(HERE/'photo_watch.inc').read_text()
    s=one(supervisor,'WAKE_USB_T=-10\n',observer+'\nWAKE_USB_T=-10\n')
    gate='[ "$FAST_WAKE_PARK_AT" -lt 0 ] && [ "$USB_RESTORE_PHOTO" = 0 ]; then\n'
    return one(s,gate+'        return 0\n',gate+'        photo_usb_window || return 0\n')

def update(ui):
    s=ui['ExperimentalVideoSettings.qml']
    s=one(s,'    property bool gyroExportEnabled:', '''    property bool autoPhocus: false
    signal autoPhocusRequested(bool enabled)
    function togglePhocus() { if (!editable) return false; autoPhocusRequested(!autoPhocus); return true; }
    property bool gyroExportEnabled:''')
    s=one(s,'"导出陀螺仪数据", "录像状态"','"导出陀螺仪数据", "USB 自动联机", "录像状态"')
    assert s.count('index === 8')==2 and s.count('index !== 8')==1
    s=s.replace('index === 8','index === 9').replace('index !== 8','index !== 9')
    s=one(s,'index !== 6 && index !== 7','index !== 6 && index !== 7 && index !== 8')
    s=one(s,'index === 6 || index === 7','index === 6 || index === 7 || index === 8')
    s=one(s,'value: index === 7 ? root.gyroExportEnabled','value: index === 8 ? root.autoPhocus : index === 7 ? root.gyroExportEnabled')
    s=one(s,'else if (index === 7) root.toggleGyroExport();',
        'else if (index === 7) root.toggleGyroExport();\n                        else if (index === 8) root.togglePhocus();')
    ui['ExperimentalVideoSettings.qml']=s
    s=ui['ExperimentalVideoUi.qml']
    s=one(s,'    property bool gyroExportEnabled:', '''    property bool autoPhocus:false
    signal autoPhocusRequested(bool enabled)
    property bool gyroExportEnabled:''')
    s=one(s,'ExperimentalVideoSettings { id:settings;', '''ExperimentalVideoSettings { id:settings
        autoPhocus:root.autoPhocus
        onAutoPhocusRequested:(enabled)=>root.autoPhocusRequested(enabled)
        ''')
    ui['ExperimentalVideoUi.qml']=s
    main=ui['main.qml']
    main=one(main,'import "ShutterCounter.js"','import "UsbPolicy.js" as UsbPolicy\nimport "ShutterCounter.js"')
    main=one(main,'    property bool videoIbisEnabled:',(HERE/'auto.inc').read_text()+'    property bool videoIbisEnabled:')
    main=one(main,'                gyroExportEnabled: root.gyroExportEnabled','''                autoPhocus: root.autoPhocus
                onAutoPhocusRequested: (enabled) => root.setPhocusPreference(enabled)
                gyroExportEnabled: root.gyroExportEnabled''')
    main=one(main,'            modeTransition.observe(v);','            modeTransition.observe(v);\n            root.checkPhocus(v);')
    main=one(main,'Component.onCompleted: { root.readGyroExportPreference();','Component.onCompleted: { root.readPhocusPreference(); root.readGyroExportPreference();')
    ui['main.qml']=main
    ui['UsbPolicy.js']=(HERE/'UsbPolicy.js').read_text()
    return ui

def build():
    m=json.loads((SOURCE/'manifest.json').read_text())
    dst=OUT/'ui'
    baseline={}
    for f in (SOURCE/'ui').iterdir():
        p='/blackbox/x2v-native-20261011/gui-tracking-20261214h/'+('assets/' if f.suffix in ('.png','.svg') else '')+f.name
        assert hashlib.sha256(f.read_bytes()).hexdigest()==m['runtime'][p]
        if f.suffix in ('.qml','.js'):baseline[f.name]=f.read_text()
    patched=update(dict(baseline))
    shutil.copytree(SOURCE/'ui',dst,dirs_exist_ok=True)
    for f,s in patched.items():
        if s!=baseline.get(f):(dst/f).write_text(s)
    print('Changed:',[f for f in patched if patched[f]!=baseline.get(f)])
if __name__=='__main__':build()
