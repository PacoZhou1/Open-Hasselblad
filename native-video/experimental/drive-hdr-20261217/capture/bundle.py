"""Package the independently tested writer as a 30p-only change."""
import json,hashlib
from pathlib import Path

def integrate(out,files,session,version):
    if version in ('20261217a6','20261217a7'):
        out=out/'capture'/'a6'
        expected='c311c045c32ea33ff40a930c7f610803e5952abb22fe1a1cb865a37339eff61c'
    else:
        assert version=='20261217a5'
        out=out/'capture'
        expected='f74040d22dde13d7ec6d387692079bf14e7ffbe1e3106550792af419470a37b6'
    def read(name):return json.loads((out/name).read_text())
    digest=lambda b:hashlib.sha256(b).hexdigest()
    cfg=read('stall30/build.json')
    p=out/'stall30'
    lib=f'/system/lib64/libx2v_quality30_{version}.so'
    binary=(p/'quality30.so').read_bytes()
    assert digest(binary)==cfg['library']==expected
    assert cfg['profile']==30 and cfg['reference']==digest(files[lib])
    for n,k in [('stats.inc','stats'),('ring.inc','policy')]:
        assert digest((p/n).read_bytes())==cfg[k]
        if version in ('20261217a6','20261217a7'):
            assert digest(Path(__file__).with_name(n).read_bytes())==cfg[k]
    assert read('boundary.json')['policy']==cfg['policy']
    runs=read('replay.json')['tests']
    assert {r['capacity'] for r in runs if r['delay']==619 and r['direct'] and not r['blocked']} >= {112,128}
    assert digest((p/'resident.c').read_bytes())==cfg['source']==read('replay.json')['receiver']==read('boundary.json')['resident']
    key=cfg['reference'].encode()
    assert files[session].count(key)==1
    files[session]=files[session].replace(key,cfg['library'].encode())
    files[lib]=binary
