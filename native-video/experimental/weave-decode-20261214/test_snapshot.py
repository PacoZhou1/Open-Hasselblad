"""Host oracle for phase, active-area origin and selective replacement."""
import subprocess, tempfile
from pathlib import Path
import numpy as np
from inspect_snapshot import DT,evaluate
HERE=Path(__file__).resolve().parent

def main():
    c=r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static struct {struct {int x0,y0,width,height,src_stride_px,dst_stride_px;} g;float white;}
pre={{16,32,3888,2912,3968,3968},65535};
static struct {unsigned iso,base;} x2v_frame_nr;
static unsigned nr_id_count;
#include "snapshot.h"
static uint16_t a[2946][3968], b[2912][3968];
int main(void) {
    for(unsigned y=0;y<2912;y++)for(unsigned x=0;x<3888;x++)
        b[y][x]=a[y+32][x+16]=5000+(x*3+y*2)%1000+(y%6==5?200:0);
    for(unsigned y=5;y<2910;y+=6)
        for(unsigned x=1;x<3888;x+=2)
            b[y][x]=(a[y+30][x+16]+a[y+34][x+16]+1)/2;
    for(nr_id_count=1;nr_id_count<40;++nr_id_count)
        weave_probe(a[0],b[0],256,400+nr_id_count);
    return fwrite(weave_frames,sizeof(weave_frames[0]),weave_n,stdout)!=6;
}'''
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/'probe'
        subprocess.run(['clang','-I',HERE,'-fsanitize=address,undefined','-x','c','-','-o',binary],input=c,text=True,check=True)
        samples=np.frombuffer(subprocess.check_output([binary]),dtype=DT)
    result=evaluate(samples)
    assert result['ids']==list(range(403,439,6))
    assert result['stats']['G']['follows_input']==1 and result['stats']['G']['follows_vertical']==0
    assert result['stats']['B']['follows_input']==0 and result['stats']['B']['follows_vertical']==1
    assert samples[0]['sample'][0,0,0,0]==5728
    print('PASS callback numbering, native mosaic alignment, unmodified G and replaced B')
if __name__=='__main__':main()
