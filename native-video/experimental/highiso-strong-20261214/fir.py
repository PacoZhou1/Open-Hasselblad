"""Single-pass, no frame memory variant for the bandwidth-limited capture path."""
from cached import *

def install(base,out,fps):
    for f in base.glob('*.h'):shutil.copyfile(f,out/f.name)
    shutil.copyfile(base/'resident.c',out/'resident.c')
    noise=(out/'noise.h').read_text()
    noise=noise[:noise.rindex('#endif')]+(HERE/'fir.inc').read_text()+'\n#endif\n'
    (out/'noise.h').write_text(noise)
    old=ROOT/'local-verification/quality-20261214'/('fast4' if fps==30 else 'fast3')/str(fps)
    shutil.copyfile(old/'nr_rows.h',out/'nr_rows.h')
    if fps==30:
        s=(out/'local_mix.h').read_text()
        s=one(s,'if(!n.iso||x<8||x>=3880||y<2||y>=2910)return v;',
               '(void)y; if(!n.iso||x<8||x>=3880)return v;')
        s=one(s,'unsigned t=g50_sample(p-7936,y%6==1),d=g50_sample(p+7936,y%6==3);',
               'unsigned t=g50_sample(p-4,cls),d=g50_sample(p+4,cls);')
        s=one(s,'unsigned m=((a+b)/2+(t+d)/2+1)/2;\n    return (m+(m+v)/2+1)/2;',
              'return ((a+b)/2+((t+d)/2+v+1)/2+1)/2;')
        (out/'local_mix.h').write_text(s.replace('x2v_cross','x2v_nr_mix'))
if __name__=='__main__':
    for fps in (30,25,24):compile_case(fps,'fir',install)
