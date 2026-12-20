"""Build a separate bounded I/O candidate. Does not stage, install, or access the camera."""
from ui_stage import Path,HERE,WORK,ROOT,one
import sys,shutil,json,hashlib,subprocess,tempfile
N=HERE.parent/'next-20261215'
sys.path.insert(0,str(N))
import compile_six as code
OUT=WORK/'stream6'
def compile_stream():
    before=(N/'native6.c').read_text()
    body=one(before,'#include "native_pose.h"','#include "native_pose.h"\n#include "stream6.inc"')
    body=one(body,'    if(ftruncate(fd,bytes+(off_t)sizeof buf))die("reserve DNG");','')
    body=one(body,'    if(stable_light(&plan))','    if(checking && stable_light(&plan))')
    body=one(body,'        if(x2v_auto6_fd(&plan)||fsync(fd)||close(fd))die("merge or sync");','''        int rc=merge_stripes(&plan);
        if(rc==-31)die("insufficient exposure, colour consistency or local stability");
        if(rc || fsync(fd)||close(fd))die("merge or sync");''')
    engine=OUT/'src'
    engine.mkdir(parents=True,exist_ok=True)
    (engine/'native6.c').write_text(body)
    for name in ['rows_file.c','rows_file.h','native_pose.h']:
        shutil.copyfile(N/name,engine/name)
    shutil.copyfile(HERE/'stream6.inc',engine/'stream6.inc')
    with tempfile.TemporaryDirectory(dir=HERE.parent)as td:
        # The compiler resolves the project's TIFF code relative to the input directory.
        code.HERE=Path(td)
        for f in engine.iterdir():shutil.copyfile(f,code.HERE/f.name)
        code.OUT=OUT
        code.compile_all()

if __name__=='__main__':compile_stream()
