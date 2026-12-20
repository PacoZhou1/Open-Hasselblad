"""Host oracle and sanitizer checks before using the stronger encoder pre-pass."""
from make import HERE,OUT,FUS,ENC,OEM,Q,M,subprocess,one,sha,sys
import shutil
def run(tag='cross'):
    assert tag.isalnum()
    d=OUT/tag/'host'
    d.mkdir(exist_ok=True)
    dest=OUT/tag/'30'
    for h in ['nr_rows.h','noise.h','noise_table.h']:
        assert len({sha(OUT/tag/rate/h) for rate in ['24','25','30']})==1
    flags=['clang','-std=c11','-Wall','-Wextra','-Werror','-O2',
      '-fsanitize=address,undefined','-fno-sanitize-recover=all',
      '-DX2V_HOST_ORACLE=1','-I',dest,'-I',ENC,'-I',FUS,'-I',OEM,'-I',M]
    src=one((Q/'test_rows.c').read_text(),'#include "rows.h"','#include "nr_rows.h"')
    start=src.index('    if(x<8')
    end=src.index('\n}',start)
    src=src[:start]+'''    if (x<8 || x>=W-8 || r<2 || r>=H-2 || c>=m.black+7328) return c;
    const unsigned left=read_bayer(full,r,x-2),right=read_bayer(full,r,x+2);
    const unsigned up=read_bayer(full,r-2,x),down=read_bayer(full,r+2,x);
    unsigned gate=m.base+(c>m.black?(c-m.black)/8:0);
    gate=gate>m.limit?m.limit:gate;
    unsigned test[4]={left,right,up,down};
    for(unsigned i=0;i<4;i++) if((unsigned)abs((int)test[i]-(int)c)>=gate)return c;
    int avg=((left+right)/2+(up+down)/2+1)/2;
    return (3*avg+c+2)/4;'''+src[end:]
    src=one(src,'m.limit<=312&&m.base<=176','m.limit<=928&&m.base<=685')
    if tag.startswith('paired'):
        i=src.index('    if (x<8')
        j=src.index('\n}',i)
        src=src[:i]+'''    if (x<8 || x>=W-8) return c;
    const int other=r^2;
    int z=read_bayer(full,other,x),v=(int)c;
    int high=v>z?v:z;
    if(high>=(int)m.black+7328)return c;
    int s=high-(int)m.black;
    int t=(int)m.base+(s>0?s/8:0);
    if(t>(int)m.limit)t=(int)m.limit;
    if(abs(v-z)>=t)return c;
    int edges=1;
    for (int i=0;i<2;i++){
        int y=i?r:other,a=read_bayer(full,y,x-2),b=read_bayer(full,y,x+2);
        if (abs((i?v:z)-a)>=t || abs((i?v:z)-b)>=t)return c;
        edges+=(a+b)/2;
    }
    int mid=((v+z)/2+edges/2+1)/2;
    return (3*mid+v+2)/4;'''+src[j:]
    elif tag.startswith('fir'):
        src=one(src,' || r<2 || r>=H-2','')
        src=one(src,'up=read_bayer(full,r-2,x),down=read_bayer(full,r+2,x);',
                    'up=read_bayer(full,r,x-4),down=read_bayer(full,r,x+4);')
        src=one(src,'int avg=((left+right)/2+(up+down)/2+1)/2;\n    return (3*avg+c+2)/4;',
            'return (2*((left+right)/2)+((up+down)/2)+c+3)/4;')
    src=one(src,'r+=369','r+=1+j*8').replace('r+369','r+1+j*8')
    (d/'oracle.c').write_text(src)
    p=d/'scalar'
    subprocess.run([*flags,d/'oracle.c','-o',p],check=True)
    subprocess.run([p],check=True)
    # Include our own versions of the neighbourhood helpers when compiling
    # the known full-frame comparison against a plan on the rendered image.
    for h in ('test_row_pool.h',):
        shutil.copyfile(M/h,d/h)
    src=(M/'test_image.c').read_text()
    (d/'test.c').write_text(src)
    scalar=one((ENC/'prr_pre.c').read_text(),'s[x - two]','*(s + x - two)')
    (d/'reference.c').write_text(scalar)
    p=d/'full'
    subprocess.run([*flags,'-DX2V_FUSED_50_NR=1',OEM/'oem_spotmap.c',d/'test.c',d/'reference.c','-o',p],check=True)
    subprocess.run([p],check=True)
if __name__=='__main__':run(*sys.argv[1:])
