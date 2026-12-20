"""Build a private demo. Test path is a fixture; no recording or control API."""
from pathlib import Path
import subprocess,sys,hashlib,os,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
OUT=ROOT/'local-verification/recording-incident-20261215/quiet'
SYS=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64'
ABI=HERE.parent.parent/'prores-raw-encoder/start.c'
def compile_wait(dest,test):
    cmd=[sys.executable,'-m','ziglang']
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    with tempfile.TemporaryDirectory() as d:
        obj=[]
        for src in [HERE/'wait_pref.c',ABI]:
            o=Path(d)/(src.stem+'.o')
            extra=['-DQROOT="/data/local/tmp/x2v-quiet-test/"'] if test else []
            subprocess.run([*cmd,'cc','-target','aarch64-linux-gnu','-std=c11','-D_GNU_SOURCE','-DX2V_ANDROID',*extra,'-O2',
               '-fno-builtin-memcmp','-fPIE','-fno-stack-protector','-Wall','-Wextra','-Werror','-c',src,'-o',o],check=True)
            obj.append(o)
        subprocess.run([*cmd,'ld.lld','-m','aarch64linux','-pie','--entry=_start','--gc-sections',
          '--dynamic-linker=/system/bin/linker64','-z','now','-z','relro','--allow-shlib-undefined',
          *obj,SYS/'libc.so','-o',dest],check=True)
if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    compile_wait(OUT/'demo',True)
    print(hashlib.sha256((OUT/'demo').read_bytes()).hexdigest())