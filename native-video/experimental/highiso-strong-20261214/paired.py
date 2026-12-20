"""Denoise paired rows in the encoder's existing pass. No secondary frame buffers."""
from guided import patch,prepare
from cached import HERE,OUT,compile_case,shutil

def modify(base,out,fps):
    patch(base,out,fps)
    s=(base/'nr_rows.h').read_text()
    (out/'nr_rows.h').write_text(s[:s.index('/* Four neighbours')]+(HERE/'pair.inc').read_text())
    (out/'noise.h').write_bytes((base/'noise.h').read_bytes())
    if fps==30:shutil.copyfile(HERE/'pair_local.h',out/'local_mix.h')
if __name__=='__main__':
    for fps in [30,25,24]:
        compile_case(fps,'paired',modify)
        prepare('paired'+str(fps),fps,OUT/'paired'/str(fps))
