"""Compare the shipped session, watcher, telemetry and AF code without extraction."""
import hashlib
import json
from pathlib import Path
import re
import tarfile

ROOT = Path(__file__).resolve().parents[4]
LOCAL = ROOT/'local-verification'


def audit(archive):
    with tarfile.open(archive) as tar:
        files={Path(m.name).name:tar.extractfile(m).read() for m in tar if m.isfile()}
    gui=files.get('main.qml',b'')
    watch=files.get('af-watch.sh',b'')
    session=files.get('session.sh',b'')
    js=files.get('FileRequests.js',b'')
    motion=re.search(rb'libx2v_motion_capture_([0-9a-z]+)\.so',session)
    keys=set(re.findall(rb'FileRequests\.(?:read|write)\(\s*"([^"]+)"',
                        b'\n'.join(v for k,v in files.items() if k.endswith('.qml'))))
    limit=re.search(rb'allocated >= (\d+)',js)
    return dict(version=archive.name.split('-')[1],
                archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                session_motion_dependency=motion[1].decode() if motion else None,
                includes_motion_so=any(k.startswith('libx2v_motion_capture_') for k in files),
                session_capture_env=b'X2V_MOTION_CAPTURE=NATIVE_MOTION_20261117' in session,
                receiver_links_motion=[k for k,v in files.items()
                    if k.endswith('.so') and b'x2v_motion_recording' in v and b'x2v_motion_begin' in v],
                af_watch_sha256=hashlib.sha256(watch).hexdigest() if watch else None,
                channels=len(keys) if js else None, limit=int(limit[1]) if limit else None,
                idle_recovery=b'reconcileAfContext' in gui if gui else None,
                same_pid_fence=b'afLastPositiveSourcePid' in gui if gui else None)


if __name__=='__main__':
    paths=sorted((ROOT/'releases').glob('x2v-202612*/x2v-*.tar'))
    paths+=sorted((LOCAL/'next-20261215/20261215z8/release').glob('x2v-*.tar'))
    paths+=sorted((LOCAL/'recovery-20261216').glob('20261216a*/release/x2v-*.tar'))
    print(json.dumps([audit(p) for p in paths], indent=2))
