"""Build the standalone file converter, no device operations or implicit paths."""
from pathlib import Path
import tempfile,subprocess,sys,json,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/next-20261215/auto6'
SIX=HERE.parent/'pixel-shift-20261215'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def compile_all():
    OUT.mkdir(parents=True,exist_ok=True)
    origin=HERE.parent/'dng/threefr_to_dng.c'
    raw=origin.read_text()
    # Unchanged bounded IFD reader, helpers and exclusive rename. The
    # single-image program's output path, resource thresholds and main
    # are deliberately not linked into the six-frame implementation.
    pre=raw[:raw.index('static void bounded_process(')]
    pre+=raw[raw.index('static int publish_noreplace('):raw.index('int main(')]
    report={'reader':sha(origin),'camera_tested':False,'versions':{}}
    with tempfile.TemporaryDirectory()as td:
        d=Path(td)
        (d/'tiff_core.inc').write_text(pre)
        for tag,cmd in [('host',['clang']),('aarch64',[sys.executable,'-B','-m','ziglang','cc','-target','aarch64-linux-musl','-static','-s'])]:
            exe=OUT/('auto6-'+tag)
            subprocess.run([*cmd,'-O3','-std=c11','-Wall','-Wextra','-Werror','-I',d,'-I',SIX,
                            HERE/'native6.c',HERE/'rows_file.c',SIX/'auto6.c','-o',exe,'-lm'],check=True)
            report['versions'][tag]={'size':exe.stat().st_size,'sha256':sha(exe)}
            print(tag,report['versions'][tag],flush=True)
    (OUT/'build.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':compile_all()
