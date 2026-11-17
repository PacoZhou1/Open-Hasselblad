#!/usr/bin/env python3
"""Run the actual mksh package actions against an isolated simulated filesystem."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[1]
OUT = WORKSPACE / 'local-verification/30fps-dynamic-rows-20261117q/permanent-package'
MANIFEST = json.loads((HERE / 'manifest.json').read_text())
SCRIPTS = HERE / 'scripts'

STAT = r'''#!/usr/bin/python3
import os,sys,math
a=sys.argv[1:]; root=os.environ['X2V_FIXTURE_ROOT']
def full(s): return root+s
if a[:2]==['-f','-c']:
 fmt=a[2]
 if fmt=='%S': print(4096);sys.exit(0)
 if fmt=='%a':
  n=int(os.environ.get('X2V_FAKE_FREE','49'))
  old=full('/system/lib64/libx2v_vot30_writerfix_20261117g.so')
  if not os.path.exists(old): n+=46
  for p in ('/system/lib64/libx2v_vot30_dynamicrows_20261117q.so','/system/etc/x2v/x2v_video_supervisor_20261117q.sh','/system/etc/x2v/x2v_product_boot_20261117q.sh'):
   for s in ('','.pending'):
    q=full(p+s)
    if os.path.exists(q): n-=math.ceil(os.path.getsize(q)/4096)
  print(n);sys.exit(0)
if a[:1]==['-c']:
 fmt,p=a[1],a[2]; size=os.stat(p).st_size
 if fmt=='%s': print(size);sys.exit(0)
 if fmt=='%h': print(os.stat(p).st_nlink);sys.exit(0)
 if fmt=='%b': print(math.ceil(size/4096)*8);sys.exit(0)
sys.exit(1)
'''

def fixture(base):
    root = base / 'root'
    root.mkdir()
    for dest, source in MANIFEST['dependency_sources'].items():
        p = root / dest.lstrip('/')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.symlink_to(WORKSPACE / source)
    old = root / MANIFEST['retire']['path'].lstrip('/')
    old.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(WORKSPACE / 'releases/x2v-20261117g-full-review-candidate/files/system/lib64/libx2v_vot30_writerfix_20261117g.so', old)
    case = root / 'blackbox/x2v-permanent-20261117q'
    shutil.copytree(HERE / 'files', case / 'payload')
    shutil.copytree(SCRIPTS, case / 'scripts')
    shutil.copyfile(HERE / 'dependencies.tsv', case / 'dependencies.tsv')
    for pid in (111, 112, 999):
        p = root / f'proc/{pid}'
        p.mkdir(parents=True)
        (p / 'maps').write_text('')
    (root / 'proc/999/cmdline').write_bytes(b'sh\0/system/etc/x2v/x2v_video_supervisor_20261117b.sh\0')
    state = root / 'tmp/x2v-product/state.json'
    state.parent.mkdir(parents=True)
    state.write_text('{"gui_ready":true,"job_kind":"","photo_ready":true,"source_pid":0,"fresh":true,"mode":"photo","session":"down","supervisor_pid":999}\n')
    fake = base / 'bin'; fake.mkdir()
    def executable(name, text):
        p = fake / name; p.write_text(text); p.chmod(0o755)
    executable('stat', STAT)
    executable('pidof', '#!/bin/sh\necho 111 112\n')
    executable('mount', '#!/bin/sh\nprintf "%s\\n" "$*" >> "$X2V_FIXTURE_ROOT/mount.log"\n')
    executable('sync', '#!/bin/sh\nexit 0\n')
    executable('restorecon', '#!/bin/sh\ncase "$1" in *dynamicrows_20261117q.so.pending) [ "${X2V_FAIL_Q_RESTORECON:-0}" != 1 ] || exit 1;; esac\nexit 0\n')
    env = os.environ.copy()
    env.update(X2V_FIXTURE_ROOT=str(root), X2V_FIXTURE_ONLY='1',
               X2V_FIXTURE_PATH=str(fake) + ':/sbin:/usr/bin:/bin:/opt/homebrew/bin')
    return root, case, env

def run(case, env, name, *args):
    return subprocess.run(['mksh', str(case / 'scripts' / name), *args], env=env,
                          text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)

def use_q(root):
    (root / 'proc/999/cmdline').write_bytes(b'sh\0/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh\0')

def check(condition, message):
    if not condition: raise AssertionError(message)

def paths(root):
    return (root / 'system/lib64/libx2v_vot30_writerfix_20261117g.so',
            root / 'system/lib64/libx2v_vot30_dynamicrows_20261117q.so',
            root / 'system/etc/x2v/x2v_video_supervisor_20261117q.sh',
            root / 'system/etc/x2v/x2v_product_boot_20261117q.sh')

results = []
OUT.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='offline-package-', dir=OUT) as tmp:
    base = Path(tmp)
    # Happy path, including the two-phase rollback with an intervening b handoff.
    one = base / 'happy'; one.mkdir(); root, case, env = fixture(one)
    old, qso, stub, boot = paths(root)
    r = run(case, env, 'stage.sh'); check(r.returncode == 0, (r.stdout, r.stderr))
    check(not old.exists() and qso.exists() and stub.exists() and not boot.exists(), 'stage state')
    r = run(case, env, 'publish.sh'); check(r.returncode != 0 and not boot.exists(), 'publish on b should fail')
    use_q(root)
    r = run(case, env, 'publish.sh'); check(r.returncode == 0 and boot.exists(), (r.stdout, r.stderr))
    r = run(case, env, 'rollback.sh', 'restore'); check(r.returncode != 0 and boot.exists(), 'restore on live q should fail')
    r = run(case, env, 'rollback.sh', 'unpublish'); check(r.returncode == 0 and not boot.exists(), (r.stdout, r.stderr))
    r = run(case, env, 'rollback.sh', 'restore'); check(r.returncode != 0 and qso.exists(), 'restore before b handoff should fail')
    (root / 'proc/999/cmdline').write_bytes(b'sh\0/system/etc/x2v/x2v_video_supervisor_20261117b.sh\0')
    r = run(case, env, 'rollback.sh', 'restore'); check(r.returncode == 0, (r.stdout, r.stderr))
    check(old.exists() and not qso.exists() and not stub.exists(), 'restore state')
    results.append('stage/publish only on q/unpublish/b-handoff/restore')

    for name in ('missing_i24', 'low_space', 'old_mapped', 'fail_q_write', 'bad_q_script'):
        d = base / name; d.mkdir(); root, case, env = fixture(d)
        old, qso, stub, boot = paths(root)
        if name == 'missing_i24': (root / 'system/lib64/libx2v_vot24_histogram_20261117i.so').unlink()
        if name == 'low_space': env['X2V_FAKE_FREE'] = '25'
        if name == 'old_mapped': (root / 'proc/111/maps').write_text('/system/lib64/libx2v_vot30_writerfix_20261117g.so\n')
        if name == 'fail_q_write': env['X2V_FAIL_Q_RESTORECON'] = '1'
        if name == 'bad_q_script':
            p = root / 'blackbox/x2v-dynamicrows-20261117q/session_q.sh'; p.parent.mkdir(parents=True); p.write_text('different existing data')
        r = run(case, env, 'stage.sh')
        check(r.returncode != 0, f'{name} unexpectedly passed')
        check(old.exists() and not qso.exists() and not stub.exists() and not boot.exists(), (name, r.stdout, r.stderr))
        if name == 'fail_q_write': check((case / 'backups/libx2v_vot30_writerfix_20261117g.so').exists(), 'missing validated backup')
        results.append(name + ': preserved 17b selector and old g30')

report = {'status':'PASS', 'tests':results, 'cases':len(results), 'runner':'mksh + isolated filesystem + mocked statfs/mount/restorecon/pidof',
          'scripts_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(SCRIPTS.glob('*.sh'))},
          'device_tested':False, 'exitcode':0}
(OUT / 'host-package-tests.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report))
