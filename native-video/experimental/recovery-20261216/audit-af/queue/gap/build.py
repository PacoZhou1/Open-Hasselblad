"""Offline AArch64 build. Never opens a device or a recording directory."""
import os
import hashlib
import json
from pathlib import Path
import tempfile
import subprocess
from candidate import HERE, BASE, OUT, ROOT, EXP, ENC, L, change
from build_probe import info, sha


def run():
    OUT.mkdir(exist_ok=True,parents=True)
    old=BASE/'g50.so'
    pin=json.loads((BASE/'receipt.json').read_text())
    assert sha(old)==pin['binary'] and sha(BASE/'resident.c')==pin['source']
    assert pin['binary']=='c9711df21d3e65b3cad2377eacc3aeb80b5cc8e41da871a19c0eaf695a66a19a'
    source=change((BASE/'resident.c').read_text())
    commands=json.loads((L/'remaining-20261214/g50triplet/receipt.json').read_text())['commands']
    cc,ld=commands[-2:]
    assert all(c[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc'] for c in (cc,ld))
    i=cc.index('-I')
    extra=[HERE,BASE,ENC,L/'remaining-20261214/g50colour',EXP/'next-20261215',
           EXP/'recording-incident-20261215/t',EXP/'highiso-strong-20261214']
    cc[i:i]=[v for d in extra for v in ('-I',str(d))]
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        p=Path(td)
        env=dict(os.environ,TMPDIR=td,ZIG_LOCAL_CACHE_DIR=str(p/'local'),
                 ZIG_GLOBAL_CACHE_DIR=str(p/'global'),PYTHONDONTWRITEBYTECODE='1')
        ld[ld.index(cc[-1])]=str(p/'resident.o')
        ld[ld.index(commands[2][-1])]=str(ENC/'prr_enc.o')
        cc[-3],cc[-1],ld[-1]=str(p/'resident.c'),str(p/'resident.o'),str(p/'trial.so')
        (p/'resident.c').write_text(source)
        for cmd in [cc,ld]:
            subprocess.run(cmd,check=True,cwd=ROOT,env=env)
        abi,sz=info(old)
        abi2,new=info(p/'trial.so')
        assert abi==abi2 and new['bss']-sz['bss']<32768
        assert b'g50-external.txt' in (p/'trial.so').read_bytes()
        assert b'policy=g50_no_nr_dpc' in (p/'trial.so').read_bytes()
        dest=OUT/'diagnostic.so'
        (p/'trial.so').replace(dest)
    return dict(baseline=pin['binary'],source=hashlib.sha256(source.encode()).hexdigest(),
                witness=sha(HERE/'witness.h'),candidate=sha(dest),
                abi_unchanged=True,camera_tested=False,delta={k:new[k]-sz[k] for k in sz})


if __name__=='__main__':
    result=run()
    (OUT/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
