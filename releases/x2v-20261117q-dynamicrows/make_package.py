#!/usr/bin/env python3
"""Create and verify a deterministic, host-only staging archive."""
import hashlib
import json
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / 'local-verification/30fps-dynamic-rows-20261117q/permanent-package'
ARCHIVE = HERE / 'x2v-20261117q-permanent.tar'
MANIFEST = json.loads((HERE / 'manifest.json').read_text())
HOST = json.loads((OUT / 'host-package-tests.json').read_text())
assert HOST['status'] == 'PASS' and HOST['exitcode'] == 0
assert HOST['scripts_sha256'] == {name: entry['sha256'] for name, entry in MANIFEST['scripts'].items()}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

members = []
for p in sorted((HERE / 'files').rglob('*')):
    if p.is_file(): members.append((p, 'payload/' + str(p.relative_to(HERE / 'files'))))
for p in sorted((HERE / 'scripts').glob('*.sh')):
    members.append((p, 'scripts/' + p.name))
for name in ('dependencies.tsv', 'manifest.json', 'README.md'):
    members.append((HERE / name, name))
assert len(members) == len(set(n for _, n in members))
with tarfile.open(ARCHIVE, 'w', format=tarfile.USTAR_FORMAT) as tf:
    for path, name in members:
        info = tf.gettarinfo(str(path), arcname=name)
        info.uid = info.gid = 0; info.uname = info.gname = ''; info.mtime = 0
        with path.open('rb') as f: tf.addfile(info, f)
with tarfile.open(ARCHIVE) as tf:
    archive_names = {m.name for m in tf.getmembers()}
    assert archive_names == {name for _, name in members}
    for p, name in members:
        assert hashlib.sha256(tf.extractfile(name).read()).hexdigest() == sha(p), name
for dest, data in MANIFEST['payload'].items():
    assert sha(HERE / 'files' / dest.lstrip('/')) == data['sha256']
for name, data in MANIFEST['scripts'].items():
    assert sha(HERE / 'scripts' / name) == data['sha256']
receipt = {'status': 'HOST_PACKAGE_PREPARED', 'archive': str(ARCHIVE.relative_to(ROOT)),
           'archive_sha256': sha(ARCHIVE), 'archive_bytes': ARCHIVE.stat().st_size,
           'manifest_sha256': sha(HERE / 'manifest.json'), 'dependencies_sha256': sha(HERE / 'dependencies.tsv'),
           'host_test_sha256': sha(OUT / 'host-package-tests.json'), 'host_tests': HOST,
           'archive_roundtrip': 'PASS', 'installed': False, 'boot_published': False,
           'camera_operations': False, 'device_acceptance_for_permanent_package': 'NOT RUN'}
(HERE / 'package-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({k: receipt[k] for k in ('status','archive','archive_sha256','archive_bytes','manifest_sha256','archive_roundtrip')}))
