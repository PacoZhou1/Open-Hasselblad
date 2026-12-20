"""Compare old/new functions compiled in a host harness, not synthetic screenshots."""
from make_receiver import *
from test_ring import parent
import subprocess
STUB=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "prr_camera_meta.h"
struct metadata {float wb_red,wb_blue; uint16_t cct;} default_meta={1.1f,1.4f,5500},clip_meta;
static struct prr_camera_meta clip_camera;
static float as_shot[2];
static int pre,native_fail,estimate_fail,reads,estimates;
static uint64_t now_ns(void){return 10;}
int x2v_capture_camera_meta(struct prr_camera_meta *o) {
    ++reads;
    memset(o,0,sizeof(*o));
    if(native_fail)return -1;
    o->valid=1;o->iso=12800;o->video_iso=12672;o->tint=20;
    o->red=2.59888f;o->blue=1.85522f;o->cct=4950;return 0;
}
static int awb_estimate(int *p,const void *s,float b,float *r,float *bl) {
    assert(p==&pre && s && b==2048);++estimates;if(estimate_fail)return -1;
    *r=3.2f;*bl=2.1f;return 0;
}
static int awb_estimate12(int *p,const void*s,float b,float*r,float*bl){
    return awb_estimate(p,s,b,r,bl);
}
'''
MAIN=r'''
int main(void) {
  for(int mode=0;mode<8;mode++){
    int packed=mode&1;native_fail=mode&2;estimate_fail=mode&4;
    estimates=reads=0;
    oldwb(&pre,packed,2048);
    struct metadata baseline=clip_meta;
    struct prr_camera_meta native=clip_camera;
    float wb[2]={as_shot[0],as_shot[1]};
    assert(estimates==1 && reads==1);
    memset(&clip_meta,0,sizeof clip_meta);
    memset(&clip_camera,0,sizeof clip_camera);
    as_shot[0]=4;as_shot[1]=6;
    estimates=reads=0;
    newwb(&pre,packed,2048);
    assert(clip_meta.wb_red==baseline.wb_red && clip_meta.wb_blue==baseline.wb_blue &&
           clip_meta.cct==baseline.cct);
    assert(!memcmp(wb,as_shot,sizeof wb));
    assert(!memcmp(&native,&clip_camera,sizeof native));
    assert(estimates==!!(native_fail||packed) && reads==1);
  }
}
'''
def extract(s,name):
    a=s.index('static void clip_wb(')
    return s[a:s.index('\n}',a)+2].replace('clip_wb(',name+'(')+'\n'
def run():
    with tempfile.TemporaryDirectory() as td:
        for rate in (24,25,30):
            s=(parent(rate)/'resident.c').read_text()
            case=STUB+extract(s,'oldwb')+extract(wb(s),'newwb')+MAIN
            out=Path(td)/'wb'
            subprocess.run(['cc','-std=c11','-Wall','-Werror','-I',HERE.parent.parent/'prr-metadata-20261116c','-x','c','-','-o',out],input=case,text=True,check=True)
            subprocess.run([out],check=True,stderr=subprocess.PIPE)
    print('PASS 3 rates * 8 packed, native and algorithm branches; bit-equal gains, camera metadata, CCT and fallbacks')
if __name__=='__main__':run()
