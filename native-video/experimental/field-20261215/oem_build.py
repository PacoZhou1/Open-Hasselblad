"""Isolated build of the OEM-shadow comparison; no device access."""
from ui_stage import Path,HERE,WORK,ROOT,one
import sys,os,shutil,json
N=HERE.parent/'next-20261215'
sys.path.insert(0,str(N))
import daily_sites as base
from compile_traces import compile_one,sha,elf_abi
import daily_verify
from g50_map import load_map
D=WORK/'oem-candidate'
H=HERE/'oem_shadow.h'

def candidate(rate):
    ref=base.OUT/'progressive'/str(rate)
    dst=D/'progressive'/str(rate)
    dst.mkdir(parents=True,exist_ok=True)
    sig=base.file_json(ref/'evidence.json')
    assert sha(ref/'resident.c')==sig['source'] and sha(ref/f'quality{rate}.so')==sig['product']
    for f in ref.glob('*.h'):shutil.copyfile(f,dst/f.name)
    shutil.copyfile(H,dst/'progressive.h')
    def patch(text):
        assert text==(base.parent(rate)/'resident.c').read_text()
        return (ref/'resident.c').read_text()
    ev=compile_one(dst,rate,patch,base.PAL/'t',('unsetenv','ferror','fgetc'))
    assert ev['source']==sig['source'] and ev['product']!=sig['product']
    assert elf_abi(ref/f'quality{rate}.so')==elf_abi(dst/f'quality{rate}.so')
    result=dict(ev,rate=rate,installed=False,header=sha(H),baseline=sig['product'])
    (dst/'evidence.json').write_text(json.dumps(result,indent=2)+'\n')
    print('offline',rate,result['product'][:12],flush=True)
    return result

def build():
    for key in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[key]=str(ROOT/'local-verification/dr-curve-20261214'/key.lower())
    return [candidate(rate)for rate in (24,25,30)]
if __name__=='__main__':build()
