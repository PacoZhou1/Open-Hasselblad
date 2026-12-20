import json
import os
from pathlib import Path
import subprocess
import tempfile
from marks import read,analyze
from probe import HERE,OUT


def join_demo(path):
    """Build the companion trace for mock clip 6. Never treat it as field data."""
    import numpy as np
    f=path/'g50q.bin'
    f.write_bytes((path/'q6.bin').read_bytes())
    h=dict(pid=p_pid(f),clip=6,clip_begin_mono_ns=1000000000,reserved=8,committed=8)
    lines=[h]
    clocks=np.zeros((8,14),dtype='<i8')
    for i in range(8):
        t=1000000000+i*20000000
        clocks[i,:11]=t+np.array([-19,-18,-17,-16,-15,-14,-13,2,0,1,1])*1000000
        lines.append(dict(native_id=i+1,arrival_mono_ns=t-20000000,own_end_mono_ns=t-13500000,
                          prepare_rc=0,flags=1029))
    (path/'frames.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in lines))
    clocks.tofile(path/'g50.bin')
    (path/'meta.json').write_text(json.dumps(dict(bytes=5200000*8,frames=8,seen=8,
                                                   slot_wait_timeout=0,lost=0)))
    report=analyze(path)
    assert report['blocked_pairs']==2 and report['ring_pressure_frames']==3
    assert report['recorded_writes']==4 and report['pair_ms']==[13.]*4
    assert report['copy_ms']==[.7]*4 and report['release_ms']==[.05]*4


def trial(mode):
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        path=Path(td)
        env=dict(os.environ,TMPDIR=td,CLANG_MODULE_CACHE_PATH=str(path/'cache'))
        cc=['cc','-std=c11','-D_DARWIN_C_SOURCE','-Wall','-Wextra','-Werror',
            '-O2','-pthread','-fsanitize='+mode,str(HERE/'host.c'),'-o','test']
        subprocess.run(cc,cwd=path,env=env,check=True,timeout=30)
        p=subprocess.run(['./test'],cwd=path,env=env,check=True,timeout=15,stderr=subprocess.PIPE)
        assert b'ERROR:' not in p.stderr and b'runtime error:' not in p.stderr
        for id,n in [(1,2133),(2,5300),(3,4),(4,0),(6,8)]:
            file=path/f'q{id}.bin'
            h=read(file,(p_pid(file),id,1000000000),n)
            assert len(h['sub'])==min(n,4096)
            assert sum(r[2] for r in h['sub'])==min(n,4096)//3
            assert h['slow']==(n+1)//2 and len(h['disk'])==min((n+1)//2,1024)
            try:
                read(file,(p_pid(file),id+1,1000000000),n)
            except ValueError:
                continue
            raise AssertionError('stale clip accepted')
        join_demo(path)
    return 'pass'


def p_pid(path):
    return int.from_bytes(path.read_bytes()[16:20],'little')


if __name__=='__main__':
    print(json.dumps({m:trial(m) for m in ('address,undefined','thread')}))
