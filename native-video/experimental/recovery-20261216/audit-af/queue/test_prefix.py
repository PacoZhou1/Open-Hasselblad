"""Observe real writer code against a memory oracle, not the camera."""
import json
import os
import struct
import subprocess
import tempfile
from probe import HERE,OUT,BASE,L
from prefix import change


def check():
    dev=L/'recovery-20261216/device'
    b1=dev/'20261216b1/50-b1-endurance'
    sample=dev/'20261216a6/motion50/frames-subset.mov'
    tail=(b1/'tail').read_bytes()
    meta=json.loads((b1/'meta.json').read_text())
    at=tail.rindex(b'stsz')
    count=struct.unpack_from('>I',tail,at+12)[0]
    sizes=struct.unpack_from('>'+str(count)+'I',tail,at+16)
    assert count==meta['frames'] and sum(sizes)==meta['bytes']
    s=change((BASE/'resident.c').read_text())
    writer=s[s.index('static int ring_write('):s.index('/* Under S.mu: frames now')]
    batch=s[s.index('        const uint64_t prefix=direct '):s.index('        if (e) x2v_writer_note(err);')]
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        from pathlib import Path
        p=Path(td)
        (p/'writer.inc').write_text(writer)
        (p/'batch.inc').write_text(batch)
        (p/'sizes').write_bytes(struct.pack('<'+str(count)+'I',*sizes))
        env=dict(os.environ,TMPDIR=td,CLANG_MODULE_CACHE_PATH=str(p/'cache'))
        subprocess.run(['cc','-O2','-Wall','-Werror','-Wextra','-fsanitize=address,undefined',
                        '-I',td,str(HERE/'prefix_test.c'),'-o','test'],cwd=td,env=env,
                       timeout=20,check=True)
        r=subprocess.run(['./test',sample,'sizes'],cwd=td,env=env,capture_output=True,
                         text=True,timeout=30)
        if r.returncode or 'runtime error:' in r.stderr:
            raise ValueError(r.stderr[-1500:])
    return dict(checks=r.stdout.strip(),samples=count,payload_bytes=sum(sizes),
                alignment=4096,capacities_mib=[32,48,64,80],sanitizers='address,undefined',
                measured_performance=False)


if __name__=='__main__':
    print(json.dumps(check(),indent=2))
