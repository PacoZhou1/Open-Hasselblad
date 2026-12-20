"""Run only the host fixture; create build and evidence under the authorized area."""
from evidence import OUT,HERE,R,sha
from pathlib import Path
import tempfile
import os
import json
import subprocess


def test(mode):
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        tmp=Path(td)
        env=dict(os.environ,TMPDIR=td,CLANG_MODULE_CACHE_PATH=str(tmp/'cache'))
        cmd=['clang','-O2','-std=c11','-Wall','-Wextra','-Werror','-pthread','-fsanitize='+mode,
             '-I',R/'player-detail/src',HERE/'test_handoff.c','-o',tmp/'test']
        subprocess.run(cmd,cwd=tmp,env=env,timeout=20,check=True)
        p=subprocess.run([tmp/'test'],cwd=tmp,env=env,timeout=20,check=True,capture_output=True)
        assert all(w not in p.stderr for w in [b'ERROR:',b'ThreadSanitizer:',b'runtime error:'])
        return dict(sanitizer=mode,**json.loads(p.stdout))


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    result=dict(scope='Synthetic ownership and stale-pair stress. Submission counts depend on random host scheduling, not camera throughput.',
                timing_bound_us=100000,queue_sha256=sha((HERE/'handoff.h').read_bytes()),
                tests=[test(m) for m in ('address,undefined','thread')])
    (OUT/'handoff.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
