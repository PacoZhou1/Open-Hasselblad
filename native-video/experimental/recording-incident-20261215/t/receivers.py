"""Build a single-purpose S delta from the same 24/25/30p receiver sources."""
from pathlib import Path
import os,sys,tempfile,json,shutil
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'stall'))
from compile_traces import ROOT,sha,compile_one,one
OUT=ROOT/'local-verification/recording-incident-20261215/t'
def owner_patch(s):
    marker='__attribute__((constructor)) static void setup(void)\n{'
    s=one(s,marker,'#include "owner.h"\n'+marker)
    a='    if (!t || strcmp(t, RESIDENT_TOKEN)) return;'
    return one(s,a,a+'''
    if (!x2v_capture_owner()) return;
    fprintf(stderr,"X2V_CAPTURE owner=%u isolated=1\\n",(unsigned)getpid());''')
def build():
    from elftools.elf.elffile import ELFFile
    libc=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64/libc.so'
    with libc.open('rb') as f:
        assert any(s.name=='unsetenv' and s['st_shndx']!='SHN_UNDEF' for s in ELFFile(f).get_section_by_name('.dynsym').iter_symbols())
    assert not (OUT/'staged').exists()
    OUT.mkdir(exist_ok=True,parents=True)
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    with tempfile.TemporaryDirectory() as tmp:
        results={}
        for rate in (30,24,25):
            results[rate]=compile_one(Path(tmp),rate,owner_patch,HERE,('unsetenv',))
            print(rate,results[rate]['imports'],flush=True)
            so=Path(tmp)/f'quality{rate}.so'
            shutil.copyfile(so,OUT/so.name)
    (OUT/'receivers.json').write_text(json.dumps(dict(owner=sha(HERE/'owner.h'),rates=results),indent=2)+'\n')
if __name__=='__main__':build()
