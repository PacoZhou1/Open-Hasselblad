"""Compare the playback draw step only. Real camera samples, host ARM scheduling.
No Mac timing below is a predicted playback rate on the camera.
"""
from pathlib import Path
import sys,json,tempfile,subprocess,ctypes,statistics,hashlib
from dpc8 import HERE,ROOT
sys.path.insert(0,str(HERE.parent/'high-iso-20261213'))
import dark_holdout as dh
import numpy as np
P=ROOT/'local-verification/remaining-20261214/play'
C=r'''
#include <pthread.h>
#include <stdatomic.h>
#include <time.h>
#include <stdint.h>
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "display_dpc.h"
#include "workers.h"
struct player {
    struct prr_view view;
    struct prr_dec dec;
    int threads;
    uint8_t *rgb;
    struct x2v_worker draw[7];
};
@RENDERERS@
static struct player p;
static double ns(void){
   struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
   return t.tv_sec*1e9+t.tv_nsec;
}
static uint8_t *dest[2];
void prepare(const uint32_t *map,int n){
    assert(n>0 && n<=X2V_DPC_MAX_SITES);
    display_map.count=n;
    memcpy(display_map.sites,map,n*sizeof *map);
    p.dec.width=3888;p.dec.height=2912;p.dec.stride=3968*2;
    p.dec.frame_bytes=p.dec.height*p.dec.stride;
    for(int i=0;i<2;i++){ dest[i]=malloc(972*728*3);assert(dest[i]); }
}
void compare(uint16_t *frame,int scale,int threads,int rev,double *out){
    struct prr_dec_meta m={.wb_red=1.9521f,.wb_blue=2.3816f,.gain=1.327148f};
    prr_view_setup(&p.view,&m,3888,2912,scale,0);
    p.threads=threads;p.dec.fva=frame;
    for(int i=0;i<2;i++) {
        int z=i^rev;p.rgb=dest[z];
        double begin=ns();
        if(z)draw_new(&p);else draw_old(&p);
        repair_display(&p.view,&p.dec,p.rgb,&display_map);
        out[z]=(ns()-begin)*1e-6;
    }
    assert(!memcmp(dest[0],dest[1],p.view.out_w*p.view.out_h*3));
}
void finish(void) {
    for(int i=0;i<7;i++)x2v_worker_close(&p.draw[i]);
    free(dest[0]);free(dest[1]);
}
'''
def renderer(target,label):
    src=P/target/'src/prr_play.c'
    receipt=json.loads((src.parents[1]/'receipt.json').read_text())
    assert hashlib.sha256(src.read_bytes()).hexdigest()==receipt['sources']['prr_play.c']
    s=src.read_text()
    return s[s.index('struct render_job {'):s.index('static void *read_fn')].replace('render_job','job_'+label).replace('static void render(','static void draw_'+label+'(')
def run():
    renderers=renderer('stream3','old')+renderer('stream4','new')
    src=P/'stream4/src'
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/'run.c').write_text(C.replace('@RENDERERS@',renderers))
        so=d/'draw.so'
        subprocess.run(['cc','-std=c11','-O3','-fPIC','-shared','-pthread','-Wall','-Werror',
            '-DX2V_GALLERY_METADATA','-I',src,d/'run.c',src/'oem_spotmap.c',src/'prr_view.c','-lm','-o',so],check=True)
        lib=ctypes.CDLL(str(so))
        lib.prepare.argtypes=[ctypes.c_void_p,ctypes.c_int]
        lib.compare.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_void_p]
        for f in [lib.prepare,lib.compare,lib.finish]:f.restype=None
        table=json.loads((dh.PRIV/'col-projected.json').read_text())[0]
        sites=np.array(sorted(set(table)),dtype=np.uint32)
        lib.prepare(sites.ctypes.data,len(sites))
        samples=[]
        for rate in (24,25,30):
            for mode in ('off','on'):
                path=dh.DARK/(str(rate)+'-'+mode+'.first-samples.mov')
                for img in dh.frames(path,3):
                    samples.append(np.pad(img,((0,0),(0,80)),mode='constant'))
        summary=[]
        for threads in (2,3,4):
            for scale in (4,8):
                times=[]
                for i in range(66):
                    frame=samples[i%len(samples)]
                    out=(ctypes.c_double*2)()
                    lib.compare(frame.ctypes.data,scale,threads,(i+i//6)%2,out)
                    if i>=6:times.append(tuple(out))
                def metric(x):return dict(median_ms=round(statistics.median(x),4),p95_ms=round(sorted(x)[56],4))
                a,b=map(metric,zip(*times))
                row=dict(threads=threads,scale=scale,pairs=len(times),stream3=a,stream4=b)
                print(row,flush=True)
                summary.append(row)
        lib.finish()
        info=dict(scope='Mac ARM64, fixed WB; six camera Bayer frames already in memory. Paired alternating execution order. Draw plus DPC only, not a device, decode, video or screen rate.',runs=summary)
        (HERE/'draw-comparison.json').write_text(json.dumps(info,indent=2)+'\n')
if __name__=='__main__':run()
