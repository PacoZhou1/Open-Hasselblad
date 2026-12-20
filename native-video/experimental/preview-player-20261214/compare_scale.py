"""Check NEON area sums, shoulder normalization and scalar edges against reference."""
from pathlib import Path
import subprocess,tempfile,sys
P=Path(__file__).resolve().parent
def test(flavour='stream2'):
    src=P.parents[2]/'local-verification/remaining-20261214/play'/flavour/'src'
    ref=(src/'prr_view.c').read_text().replace('defined(__aarch64__)','0')
    if sys.platform!='darwin':raise SystemExit('run on an ARM64 host')
    main=r'''
#include "prr_view.h"
#include <stdlib.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#ifndef __aarch64__
#error ARM64 required
#endif
extern void ref_rows(const struct prr_view*,const uint16_t*,int,uint8_t*,int,int);
int main(){
    unsigned long samples=0, sum=0, maxi=0;
    enum {STRIDE=4096, W=3888, H=112};
    uint16_t *b=calloc(H*STRIDE,2);
    uint8_t a[486*14*3], r[486*14*3];
    for(int variant=0;variant<6;variant++)for(int phase=0;phase<4;phase++){
        for(int i=0;i<H*STRIDE;i++)
            b[i]=variant==0?256:variant==1?65535:variant==2?rand()%4096:rand()%65536;
        struct prr_view v;
        struct prr_dec_meta m={.bayer=phase,.wb_red=1.65f,.wb_blue=1.25f};
        if(variant>=4)m.matrix[0]=m.matrix[4]=m.matrix[8]=.75f;
        prr_view_setup(&v,&m,W,H,8,0);
        memset(a,0,sizeof a);memset(r,255,sizeof r);
        ref_rows(&v,b,STRIDE*2,r,0,H/8);
        prr_view_rows(&v,b,STRIDE*2,a,0,5);
        prr_view_rows(&v,b,STRIDE*2,a,5,H/8);
        for(size_t i=0;i<sizeof a;i++){
            unsigned d=abs(r[i]-a[i]);
            sum+=d;samples++;if(maxi<d)maxi=d;
        }
    }
    free(b);
    printf("%lu components, max delta %lu, mean %.8f\n",samples,maxi,(double)sum/samples);
    assert(maxi<=1 && sum*100<samples);
}
'''
    with tempfile.TemporaryDirectory() as d:
        q=Path(d)
        (q/'ref.c').write_text(ref.replace('prr_view_rows(','ref_rows(').replace('prr_view_setup(','ref_setup('))
        (q/'test.c').write_text(main)
        subprocess.run(['clang','-O2','-fsanitize=undefined,address','-fno-sanitize-recover=all','-I',src,src/'prr_view.c',q/'ref.c',q/'test.c','-o',q/'a'],check=True)
        subprocess.run([q/'a'],check=True)
if __name__=='__main__':test(*sys.argv[1:])
