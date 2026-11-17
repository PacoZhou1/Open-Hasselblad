"""Build the opt-in motion export delta without operating the camera."""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = HERE.parent / 'gyro-ibis-20261117'
PREVIOUS = ROOT / 'releases/x2v-20261117a-motion-candidate/files'
OUT = ROOT / 'releases/x2v-20261117b-gyro-export'
VERSION = '20261117b'
OLD_GUI = 'gui-tracking-20261117m'
GUI = 'gui-tracking-20261117n'
commands = []


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    commands.append(command)


def edit(path, changes):
    text = path.read_text()
    for old, new in changes:
        assert text.count(old) == 1, (path.name, old, text.count(old))
        text = text.replace(old, new, 1)
    path.write_text(text)


# Recompile the export gate only; reuse the accepted sensor/RAW/AF objects
# and all three frame-rate recording libraries byte for byte.
previous = json.loads((BASE / 'capture-build.json').read_text())['commands']
compile_command = next(c.copy() for c in previous
                       if '-c' in c and c[-3].endswith('/motion_capture.c'))
compile_command[-3] = str(HERE / 'motion_capture.c')
compile_command[-1] = str(HERE / 'motion_capture.o')
run(compile_command)
link = next(c.copy() for c in previous if '-shared' in c
            and c[-1].endswith('/libx2v_motion_capture_20261117a.so'))
link = [str(HERE / 'motion_capture.o') if a == str(BASE / 'motion_capture.o')
        else a for a in link]
link[-1] = str(HERE / f'libx2v_motion_capture_{VERSION}.so')
run(link)

gui = HERE / GUI
shutil.copytree(BASE / OLD_GUI, gui, dirs_exist_ok=True)
edit(gui / 'ExperimentalVideoSettings.qml', [
    ('    property bool videoIbisEnabled: false',
     '    property bool gyroExportEnabled: false\n'
     '    signal gyroExportRequested(bool enabled)\n'
     '    function toggleGyroExport() { if (!editable) return false; gyroExportRequested(!gyroExportEnabled); return true; }\n'
     '    property bool videoIbisEnabled: false'),
    ('    Flickable {', '    Flickable {\n        objectName: "x2vExperimentalSettingsScroll"'),
    ('"视频防抖", "录像状态"', '"视频防抖", "导出陀螺仪数据", "录像状态"'),
    ('visible: index !== 2 && index !== 5 && index !== 6',
     'visible: index !== 2 && index !== 5 && index !== 6 && index !== 7'),
    ('color: index === 7 ?', 'color: index === 8 ?'),
    ('visible: index === 2 || index === 5 || index === 6',
     'visible: index === 2 || index === 5 || index === 6 || index === 7'),
    ('value: index === 6 ?', 'value: index === 7 ? root.gyroExportEnabled : index === 6 ?'),
    ('visible: index === 7', 'visible: index === 8'),
    ('enabled: root.editable && index !== 7 && index !== 0',
     'enabled: root.editable && index !== 8 && index !== 0'),
    ('else if (index === 6) root.toggleVideoIbis();',
     'else if (index === 6) root.toggleVideoIbis();\n'
     '                        else if (index === 7) root.toggleGyroExport();'),
])
edit(gui / 'ExperimentalVideoUi.qml', [
    ('    property bool videoIbisEnabled:false',
     '    property bool gyroExportEnabled:false\n'
     '    signal gyroExportRequested(bool enabled)\n'
     '    function toggleGyroExport(){return settings.toggleGyroExport();}\n'
     '    property bool videoIbisEnabled:false'),
    ('ExperimentalVideoSettings { id:settings;',
     'ExperimentalVideoSettings { id:settings;gyroExportEnabled:root.gyroExportEnabled;'
     'onGyroExportRequested:(enabled)=>root.gyroExportRequested(enabled);'),
])
edit(gui / 'main.qml', [
    ('                videoIbisEnabled: root.videoIbisEnabled',
     '                gyroExportEnabled: root.gyroExportEnabled\n'
     '                onGyroExportRequested: (enabled) => root.setGyroExportPreference(enabled)\n'
     '                videoIbisEnabled: root.videoIbisEnabled'),
    ('    property bool videoIbisEnabled: false', '''    property bool gyroExportEnabled: false
    function readGyroExportPreference() {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", "file:///blackbox/x2v-native-20261011/product/gyro-export.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.gyroExportEnabled = String(xhr.responseText || "").trim() === "1"; };
        xhr.send();
    }
    function setGyroExportPreference(enabled) {
        var xhr = new XMLHttpRequest();
        xhr.open("PUT", "file:///blackbox/x2v-native-20261011/product/gyro-export.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.readGyroExportPreference(); };
        xhr.send(enabled ? "1\\n" : "0\\n");
    }
    property bool videoIbisEnabled: false'''),
    ('Component.onCompleted: { root.readVideoIbisPreference();',
     'Component.onCompleted: { root.readGyroExportPreference(); root.readVideoIbisPreference();'),
    ('else if (/^ibistoggle\\d*$/.test(cmd))',
     'else if (/^gyroexporttoggle\\d*$/.test(cmd)) { if (experimentalUiLoader.item) experimentalUiLoader.item.toggleGyroExport(); }\n'
     '                else if (/^ibistoggle\\d*$/.test(cmd))'),
])
loader = (BASE / 'libx2v_gui_motion_20261117a.so').read_bytes()
assert len(OLD_GUI) == len(GUI)
assert loader.count(OLD_GUI.encode('utf-16-le')) > 0
loader = loader.replace(OLD_GUI.encode('utf-16-le'), GUI.encode('utf-16-le'))
(HERE / f'libx2v_gui_motion_{VERSION}.so').write_bytes(loader)

payload = {}


def put(destination, data):
    file = OUT / 'files' / destination.lstrip('/')
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    if destination.endswith('.sh'):
        subprocess.run(['sh', '-n', str(file)], check=True)
    payload[destination] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


etc = '/system/etc/x2v/'
session = etc + f'x2v_video_session_{VERSION}.sh'
supervisor = etc + f'x2v_video_supervisor_{VERSION}.sh'
boot = etc + f'x2v_product_boot_{VERSION}.sh'
for stem in ('motion_capture', 'gui_motion'):
    name = f'libx2v_{stem}_{VERSION}.so'
    put('/system/lib64/' + name, (HERE / name).read_bytes())
text = (PREVIOUS / 'system/etc/x2v/x2v_video_session_20261117a.sh').read_text()
old = 'libx2v_motion_capture_20261117a.so'
assert text.count(old) == 1
put(session, text.replace(old, f'libx2v_motion_capture_{VERSION}.so').encode())
text = (PREVIOUS / 'system/etc/x2v/x2v_video_supervisor_20261117a.sh').read_text()
old_loader_hash = hashlib.sha256((BASE / 'libx2v_gui_motion_20261117a.so').read_bytes()).hexdigest()
for old, new in [('x2v_video_session_20261117a.sh', Path(session).name),
                 ('libx2v_gui_motion_20261117a.so', f'libx2v_gui_motion_{VERSION}.so'),
                 (OLD_GUI, GUI), (old_loader_hash, hashlib.sha256(loader).hexdigest())]:
    assert old in text, old
    text = text.replace(old, new)
put(supervisor, text.encode())
text = (PREVIOUS / 'system/etc/x2v/x2v_product_boot_20261117a.sh').read_text()
assert text.count('x2v_video_supervisor_20261117a.sh') == 1
put(boot, text.replace('x2v_video_supervisor_20261117a.sh', Path(supervisor).name).encode())
for file in sorted(gui.rglob('*')):
    if file.is_file():
        put('/blackbox/x2v-native-20261011/' + GUI + '/' + str(file.relative_to(gui)),
            file.read_bytes())
receipt = dict(version=VERSION, prepared_at=datetime.now().astimezone().isoformat(),
               installed=False, requires_base_release='20261117a',
               boot=boot, supervisor=supervisor, session=session,
               gui_directory='/blackbox/x2v-native-20261011/' + GUI,
               fallback_boot=etc + 'x2v_product_boot_20261117a.sh',
               changed_payload=list(payload), files=payload,
               preference='/blackbox/x2v-native-20261011/product/gyro-export.enabled',
               export_default=False, preference_latched_at='start of each PRAW take',
               recording_locks_setting=True, video_ibis_independent=True,
               motion_files_when_disabled=[],
               existing_files_preserved=True, calibration_complete=False,
               unchanged='all 24/25/30 fps residents, sensor graph, ISP, RAW, AF, exposure and codec')
(OUT / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
(HERE / 'build-receipt.json').write_text(json.dumps(dict(commands=commands, release=str(OUT)), indent=2) + '\n')
print(json.dumps(dict(version=VERSION, files=len(payload), camera_operations=False)))
