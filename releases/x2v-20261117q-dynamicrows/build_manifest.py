#!/usr/bin/env python3
"""Build the offline manifest; never contacts the camera or changes a release source."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

deps = {}
sources = {}
def add(release, entry):
    if 'dest' in entry:
        dest, size, sha = entry['dest'], entry['bytes'], entry['sha256']
    else:
        dest, values = entry
        size, sha = values['bytes'], values['sha256']
    source = ROOT / release / 'files' / dest.lstrip('/')
    assert source.is_file(), source
    assert source.stat().st_size == size and digest(source) == sha, source
    assert dest not in deps or deps[dest] == (sha, size), dest
    deps[dest] = (sha, size)
    sources[dest] = str(source.relative_to(ROOT))

def load(rel):
    d = json.loads((ROOT / rel / 'receipt.json').read_text())['files']
    return d.items() if isinstance(d, dict) else d

b = 'releases/x2v-20261117b-gyro-export'
for e in load(b):
    add(b, e)
a = 'releases/x2v-20261117a-motion-candidate'
for e in load(a):
    if any('libx2v_vot' + fps + '_motion_20261117a.so' in e[0] for fps in ('24', '25', '30')) or 'x2v_motion_storage_20261117a.sh' in e[0]:
        add(a, e)
g = 'releases/x2v-20261117g-full-review-candidate'
for e in load(g):
    if any(s in e[0] for s in ('libx2v_vot_observer_20261117g.so', 'libx2v_capture_entry_20261117g.so', 'x2v_af_intent_init_20261117f.sh')):
        add(g, e)
h = 'releases/x2v-20261117h-histogram-candidate'
for e in load(h):
    if '/gui-tracking-20261117s/' in e[0] or 'libx2v_gui_motion_20261117h.so' in e[0]:
        add(h, e)
i = 'releases/x2v-20261117i-histogram-24-25-candidate'
for e in load(i):
    if any(s in e[0] for s in ('libx2v_vot24_histogram_20261117i.so', 'libx2v_vot25_histogram_20261117i.so')):
        add(i, e)
c = 'releases/x2v-20261116c'
for e in load(c):
    if any(s in e['dest'] for s in ('x2v_vot_preference_20261113b.sh', 'x2v_vot_preference_daemon_20261113f.sh', 'x2v_prefsync_20261113b', 'video-afc-watch_20261111y.sh', 'libx2v_mfguard_meta_20261116c.so', 'libx2v_vot_observer_20261111g_trial.so', 'x2v_prr_play_20261110a', 'hb722_reference_20261110c.bin', 'x2v-touch-tracking-20261113-aecache-c-trial/imx861bqr_hb722.', 'x2v-vot-rates-20261113g/25/imx861bqr_hb722.', 'x2v-vot-rates-20261113g/30/imx861bqr_hb722.')):
        add(c, e)

required = ['libx2v_vot24_motion_20261117a.so', 'libx2v_vot25_motion_20261117a.so', 'libx2v_vot30_motion_20261117a.so', 'x2v_motion_storage_20261117a.sh', 'libx2v_vot24_histogram_20261117i.so', 'libx2v_vot25_histogram_20261117i.so', 'x2v_af_intent_init_20261117f.sh', 'x2v_prefsync_20261113b', 'x2v_vot_preference_daemon_20261113f.sh', 'libx2v_gui_motion_20261117h.so', 'gui-tracking-20261117s/main.qml']
for item in required:
    assert any(item in k for k in deps), item

lines = ''.join(f'{sha} {size} {path}\n' for path, (sha, size) in sorted(deps.items()))
(OUT / 'dependencies.tsv').write_text(lines)
payload = {}
for file in sorted((OUT / 'files').rglob('*')):
    if file.is_file():
        dest = '/' + str(file.relative_to(OUT / 'files'))
        payload[dest] = {'sha256': digest(file), 'bytes': file.stat().st_size}
expected_payload = {
    '/system/lib64/libx2v_vot30_dynamicrows_20261117q.so': '045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6',
    '/system/etc/x2v/x2v_product_boot_20261117q.sh': '5961e287647da32e0dd13a41056d15764182073fdfdc00d9e062d47679031347',
    '/system/etc/x2v/x2v_video_supervisor_20261117q.sh': '93a3a193fd350c08cf065342e67a40d797a9f7b30945296a65c142ddfe971482',
    '/blackbox/x2v-dynamicrows-20261117q/session_q.sh': '61871ce9d8b32bbd7f088491f3d1b107e8e5299a00ed55b37d2580333682493f',
    '/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh': '5bedb4ccff1cb68f3b98eac3799bf24cdfc97d00963668e894b718369e52adac'}
assert set(payload) == set(expected_payload)
assert all(payload[k]['sha256'] == v for k, v in expected_payload.items())
assert digest(OUT / 'dependencies.tsv') == 'b2a3d9051cf99127661d115fb5c1ec33e60544bd79f8d403a0c9aa048c97b9c3'
scripts = {f.name: {'sha256': digest(f), 'bytes': f.stat().st_size} for f in sorted((OUT / 'scripts').glob('*.sh'))}

manifest = {'version': '20261117q-dynamicrows', 'status': 'prepared; no camera operation or boot publication',
    'payload': payload, 'scripts': scripts, 'dependencies_tsv_sha256': digest(OUT / 'dependencies.tsv'),
    'dependency_sources': sources, 'retire': {'path': '/system/lib64/libx2v_vot30_writerfix_20261117g.so',
    'sha256': '356e55c96a75223d31bd18210b563dfbebe0162273e8fc10b9062f5e61e1f2e2', 'bytes': 186272},
    'tested_q': {'source_receipt_sha256': 'c28c2776bee9ece2dd1fd58a2eec9692141f3cad5029bddcf4ae20115fa91955',
    'first_run': 'local-verification/30fps-dynamic-rows-20261117q/device/observe17q30-report.json',
    'second_run': 'local-verification/30fps-dynamic-rows-20261117q/device/long28/observe17q30-report.json'},
    'boot': '17q wrapper -> 17b preference recovery -> 17q system stub -> tested blackbox q supervisor',
    'boot_published': False, 'installed': False, 'device_tested_as_permanent_release': False}
(OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
print(f'{len(payload)} payload files; {len(deps)} verified inherited dependencies')
