"""Prepare a reviewable delta release. This never contacts or activates a camera."""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
VERSION = '20261117a'
OUT = ROOT / 'releases' / ('x2v-' + VERSION + '-motion-candidate')
FILES = OUT / 'files'
BASE = ROOT / 'releases/x2v-20261116c/files'
ETC = '/system/etc/x2v/'
GUI = '/blackbox/x2v-native-20261011/gui-tracking-20261117m'
payload = {}


def put(destination, data):
    path = FILES / destination.lstrip('/')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if destination.endswith('.sh'):
        subprocess.run(['sh', '-n', str(path)], check=True)
    payload[destination] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


for fps in (24, 25, 30):
    name = f'libx2v_vot{fps}_motion_{VERSION}.so'
    put('/system/lib64/' + name, (HERE / str(fps) / name).read_bytes())
for name in ('libx2v_motion_capture_20261117a.so', 'libx2v_gui_motion_20261117a.so'):
    put('/system/lib64/' + name, (HERE / name).read_bytes())

storage = ETC + 'x2v_motion_storage_' + VERSION + '.sh'
session = ETC + 'x2v_video_session_' + VERSION + '.sh'
supervisor = ETC + 'x2v_video_supervisor_' + VERSION + '.sh'
boot = ETC + 'x2v_product_boot_' + VERSION + '.sh'
put(storage, (HERE / 'flat-motion.sh').read_bytes())
text = (HERE / 'session-capture.sh').read_text()
assert text.count('/blackbox/x2v-motion-20261117/flat-motion.sh') == 1
put(session, text.replace('/blackbox/x2v-motion-20261117/flat-motion.sh', storage).encode())
text = (HERE / 'supervisor-capture.sh').read_text()
assert text.count('SESSION=/blackbox/x2v-motion-20261117/session-capture.sh') == 1
put(supervisor, text.replace('SESSION=/blackbox/x2v-motion-20261117/session-capture.sh',
                             'SESSION=' + session).encode())
text = (BASE / (ETC + 'x2v_product_boot_20261116c.sh').lstrip('/')).read_text()
assert text.count('x2v_video_supervisor_20261116c.sh') == 1
put(boot, text.replace('x2v_video_supervisor_20261116c.sh', Path(supervisor).name).encode())
for file in sorted((HERE / Path(GUI).name).rglob('*')):
    if file.is_file():
        put(GUI + '/' + str(file.relative_to(HERE / Path(GUI).name)), file.read_bytes())

receipt = dict(
    version=VERSION, status='candidate; not activated by this build script',
    prepared_at=datetime.now().astimezone().isoformat(), firmware='1.3.16.2',
    camera_service_build_id='d3e171ed09f9695bf5e99511ca1fe37d',
    requires_base_release='20261116c', includes_base_dependencies=False,
    boot=boot, session=session, supervisor=supervisor, gui_directory=GUI,
    fallback_boot='/system/etc/x2v/x2v_product_boot_20261116c.sh',
    installed=False, cold_boot_verified=False,
    changed_payload=list(payload), files=payload,
    unchanged='graph, ISP, RAW correction, AF, exposure, ProRes encoder and original RAW camera metadata',
    calibration=dict(gyro_units=False, gyro_axes=False, optical_sync=False,
                     sensor_displacement_units=False, moving_camera_ibis_quality=False),
    implemented=['native IMU capture with original binary observations',
                 'accepted-frame native timestamps and source frame IDs',
                 'GCSV publication adjacent to PRAW MOV',
                 'native IBIS preference in Experimental menu',
                 'bounded original actuator-position reads during IBIS PRAW',
                 'native power/suspend/forced-mode checks and stock policy on release'],
    evidence_directory='local-verification/gyro-ibis-20261117',
    limitations=['Gyroflow parsing/render path tested; physical motion calibration remains pending.',
                 'Native Resolve Camera Gyro mode is not enabled by this release.',
                 'No production gyrf timestamp assertion is embedded before optical calibration.',
                 'Native Half acknowledgements do not by themselves prove moving-camera stabilization quality.'])
previous = OUT / 'receipt.json'
if previous.exists():
    observed = json.loads(previous.read_text())
    # Repackaging byte-identical payloads must not erase an actual device
    # installation receipt; different bytes always start as an uninstalled
    # candidate, even when the human-readable version string was reused.
    if observed.get('files') == payload:
        for key in ('installed', 'cold_boot_verified', 'installation_evidence',
                    'boot_reload_verification', 'status'):
            if key in observed:
                receipt[key] = observed[key]
(OUT / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
(OUT / 'README.md').write_text('''# X2V 20261117a motion candidate

在已验收的20261116c基础上增加真实机身陀螺仪记录和原厂防抖调用。
实验性功能中增加“视频防抖”，记录文件与PRAW同名；原始IMU、帧时钟和机构位置保留在SSD的`.x2v-meta`。

这是依赖20261116c的增量候选包，生成操作不会安装，也不会修改启动项。
仅适配相机固件1.3.16.2和已记录的camera-service Build ID。
旧版20261116c保留作为回退。

24/25/30fps并录与Gyroflow/Resolve OpenFX的数据链路已有真实测试。
轴向、角速度比例、曝光时序和实际晃动下的防抖效果仍需运动标定。
不能把格式兼容或原厂模式应答当作最终增稳效果；不能宣称达芬奇原生Camera Gyro已经接通。
这些限制同时保留在录制的motion.json中。
''')
print(json.dumps(dict(directory=str(OUT), changed_files=len(payload),
                      changed_bytes=sum(v['bytes'] for v in payload.values()),
                      camera_operations=False, activated=False)))
