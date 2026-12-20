"""Build isolated D30 paired-tile probe from exactly the 14j capture code."""
from pathlib import Path
import subprocess, json, sys, shutil,os
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'highiso-strong-20261214'))
from make import sha,one,elf_abi
B=ROOT/'local-verification/remaining-20261214'
BASE=B/'integrated/30'
OUT=B/'weave-pair'
LIB='quality30.so'
def build():
    receipt=json.loads((BASE/'receipt.json').read_text())
    ver=json.loads((B/'20261214j/manifest.json').read_text())
    assert ver['files']['/system/lib64/libx2v_quality30_20261214j.so']==receipt['sha256']==sha(BASE/LIB)
    assert receipt['source']==sha(BASE/'resident.c')
    assert all(sha(BASE/n)==h for n,h in receipt['headers'].items())
    assert not (OUT/'staged').exists()
    OUT.mkdir(exist_ok=True)
    for n in receipt['headers']:shutil.copyfile(BASE/n,OUT/n)
    shutil.copyfile(HERE/'snapshot.h',OUT/'snapshot.h')
    s=(BASE/'resident.c').read_text()
    s=one(s,'#include "fused_nr.h"','#include "fused_nr.h"\n#include "snapshot.h"')
    s=one(s,'    nr_reset();','    weave_n=0;\n    nr_reset();')
    s=one(s,'        /* All pool writes joined;', '''        weave_probe(src,enc.fr[fs].va,black,u32(frame,0xb4));
        /* All pool writes joined;''')
    s=one(s,'    tools_trace_save();','''    if (weave_n) write_file(LIVE_DIR "/weave.bin",weave_frames,sizeof(weave_frames[0])*weave_n);
    tools_trace_save();''')
    (OUT/'resident.c').write_text(s)
    for cmd in receipt['commands']:
        actual=[arg.replace(str(BASE),str(OUT)) for arg in cmd]
        assert str(OUT) in actual[-1]
        subprocess.run(actual,cwd=ROOT,check=True)
    assert elf_abi(BASE/LIB)==elf_abi(OUT/LIB)
    r=dict(parent=receipt['sha256'],sha256=sha(OUT/LIB),fps=30,elf_abi_match=True,
           source=sha(OUT/'resident.c'),probe=sha(OUT/'snapshot.h'),trial_only=True)
    (OUT/'receipt.json').write_text(json.dumps(r,indent=2)+'\n')
    print('D30 same-callback tiles',r['sha256'][:16],(OUT/LIB).stat().st_size)
if __name__=='__main__':build()
