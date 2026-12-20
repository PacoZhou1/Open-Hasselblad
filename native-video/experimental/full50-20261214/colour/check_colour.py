"""A full scalar reference, thread & DPC oracle, then a paired host-only benchmark."""
from make_colour import *

def check(taps=5):
    if taps not in (3,5):raise ValueError('unsupported kernel')
    DEST=B/('g50triplet' if taps==3 else 'g50colour')
    old=B/'fir'/'host'
    d=DEST/'tests'; d.mkdir(exist_ok=True)
    src=SNAP/'prores-raw-encoder'
    oem=F.parent/'standby-usb-noise-20261209/oem'
    flags=['clang','-std=c11','-Wall','-Wextra','-Werror','-O2','-fsanitize=address,undefined',
       '-fno-sanitize-recover=all','-I',DEST,'-I',src,'-I',FUS,'-I',oem,'-I',F]
    oracle=one((old/'oracle.c').read_text(),'if (x<8 || x>=W-8 ||','if (((x^r)&1) || x<16 || x>=W-16 ||')
    if taps==3:
        a=oracle.index('    const unsigned up=read_bayer')
        b=oracle.index('\n}',a)
        oracle=oracle[:a]+'''    unsigned gate=m.base+(c>m.black?(c-m.black)/8:0);
    if(gate>m.limit)gate=m.limit;
    if((unsigned)abs((int)left-(int)c)>=gate||(unsigned)abs((int)right-(int)c)>=gate)return c;
    return (left+right+2*c+2)/4;'''+oracle[b:]
    (d/'oracle.c').write_text(oracle)
    subprocess.run([*flags,d/'oracle.c','-o',d/'oracle'],check=True)
    subprocess.run([d/'oracle'],check=True)
    shutil.copyfile(F/'test_image.c',d/'image.c')
    shutil.copyfile(F/'test_row_pool.h',d/'test_row_pool.h')
    subprocess.run([*flags,'-DX2V_FUSED_50_NR=1',oem/'oem_spotmap.c',d/'image.c',old/'reference.c','-o',d/'image'],check=True)
    subprocess.run([d/'image'],check=True)

if __name__=='__main__':check(3 if '--triple' in sys.argv else 5)
