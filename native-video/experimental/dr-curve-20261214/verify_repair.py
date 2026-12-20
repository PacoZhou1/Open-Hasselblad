"""Prove 13b re-repair after downscale matches full rerender on owned pixels.

Host only. The OEM site list remains private. Include two-armed-sites in a cell,
white linear neighbours (sensitive to stale LUTs), and padded decoder stride.
"""
import ctypes as c
import json
import struct
import subprocess as sp

import numpy as np

from candidate import OUT, PLAYER, check, h, display_repair, modified
from display_audit import BASE, W, H, PRIV, bayer
from verify_player import compile_player

WRAP = """
#include <stdio.h>
#include "prr_view.h"
#include "display_dpc.h"
int repair(const uint16_t *raw,const float *p,uint8_t *dst,const uint32_t *sites,
           unsigned count,unsigned stride,int skip) {
    struct prr_view view;
    struct prr_dec_meta m={0};
    struct prr_dec *d=calloc(1,sizeof *d);
    if (!d || count>X2V_DPC_MAX_SITES) return -1;
    m.wb_red=p[0];m.wb_blue=p[1];m.gain=p[11];
    memcpy(m.matrix,p+2,9*sizeof(float));
    prr_view_setup(&view,&m,3888,2912,4,0);
    d->width=3888;d->height=2912;d->stride=stride*2;
    d->fva=(uint16_t *)raw;
    d->frame_bytes=2912*stride*2;
    d->sync_rc=skip;
    display_map.count=count;
    memcpy(display_map.sites,sites,count*4);
    int n=repair_display(&view,d,dst,&display_map);
    free(d);
    return n;
}
"""


def tool(label,src):
    path=OUT/('dpc-'+label+'.dylib')
    sp.run(['cc','-std=c11','-O2','-DX2V_GALLERY_METADATA','-dynamiclib','-I',src,src/'prr_view.c',src/'oem_spotmap.c',
            '-x','c','-','-o',path],input='#include <stdlib.h>\n'+WRAP,text=True,check=True)
    lib=c.CDLL(str(path))
    repair=lib.repair
    repair.argtypes=[c.c_void_p]*4+[c.c_uint]*2+[c.c_int]
    repair.restype=c.c_int
    owned=lib.x2v_dpc_repair
    owned.restype=c.c_int
    owned.argtypes=[c.c_void_p,c.c_size_t,c.c_size_t,c.c_void_p,c.c_size_t,c.c_void_p,c.POINTER(c.c_size_t)]
    return repair,owned


def camera_meta(f):
    with f.open('rb') as fp:
        head=fp.read(65536)
    return np.array(struct.unpack_from('>12f',head,head.index(b'prrf')+24),'<f4')


def test(player, repair, owned, a, p, sites):
    src=np.full((H,3968),0xabab,'<u2')
    src[:,:W]=a
    shape=src.shape
    check(a.shape==(H,W) and sites.dtype=='<u4' and len(sites)<=32768,'shape')
    before=h(src)
    sp=shape[1]
    after=src.copy()
    patches=np.zeros(len(sites),'<u4')
    actual=c.c_size_t()
    status=owned(after.ctypes.data,sp,after.size,sites.ctypes.data,len(sites),patches.ctypes.data,c.byref(actual))
    check(status==0,'DPC failed')
    expected=player(after,p,w=W)
    onscreen=player(src,p,w=W)
    original=onscreen.copy()
    args=(src.ctypes.data,p.ctypes.data,onscreen.ctypes.data,sites.ctypes.data,len(sites),sp)
    check(repair(*args,1)==0 and np.array_equal(onscreen,original),'unexpected patch on unsynced data')
    n=repair(*args,0)
    check(actual.value==n and h(src)==before,'repair count or source changed')
    diff=abs(onscreen.astype('i2')-expected)
    check(diff.max()<=1,'rerender mismatch')
    check(np.all(after[:,W:]==0xabab),'padding damage')
    return dict(repairs=n,changed_rgb_pixels=int((original!=onscreen).any(-1).sum()),
                different_components=int((diff!=0).sum()),max_error_code=int(diff.max()))


def main():
    src=OUT/'player/src'
    oldsrc=PLAYER/'src'
    check((src/'prr_view.c').read_text()==modified(),'stale player')
    check((src/'display_dpc.h').read_text()==display_repair((oldsrc/'display_dpc.h').read_text()),'stale display DPC')
    tools={label:(compile_player(label,s),*tool(label,s)) for label,s in [('old',oldsrc),('new',src)]}
    sites=np.asarray(sorted(set(json.loads((PRIV/'col-projected.json').read_text())[0])),'<u4')
    check(len(sites)==5091,'unexpected map size')
    data={}
    for name,f in [('dec13',PRIV/'X2V_PRR_20261213_074736.mov'),
                   ('A+2EV',BASE/'video-tools-20261110/exposure/a400_plus2/first.mov'),
                   ('dpc_off_24',BASE/'video-standby-usb-noise-20261209/device-dpc/decoded/24-off.first-samples.mov'),
                   ('dpc_off_25',BASE/'video-standby-usb-noise-20261209/device-dpc/decoded/25-off.first-samples.mov'),
                   ('dpc_off_30',BASE/'video-standby-usb-noise-20261209/device-dpc/decoded/30-off.first-samples.mov'),
                   ('dark_v2',BASE/'oem-dark-13b-20261213/v2/trial.first.mov')]:
        raw=bayer(f)
        meta=camera_meta(f)
        data[name]={k:test(*t,raw,meta,sites) for k,t in tools.items()}
        check(data[name]['old']['repairs']==data[name]['new']['repairs'],'DPC changed')
    # Force one red and one blue sample per 4x4, choose several intra-cell positions.
    # Vary the brightness and high channel so stale clipping can't pass.
    yy=np.arange(H,dtype='<u2')[:,None]
    raw=np.broadcast_to((yy//4*76+3600).astype('<u2'),(H,W)).copy()
    spec=[]
    # Leave one empty cell so that separate planted spikes cannot veto each
    # other through a same-colour diagonal neighbour.
    for i,y in enumerate(range(4,H-4,8)):
        x=32+(i%32)*4
        for k in [0,1,4,5]:
            yp=y+k//4+(i%2)*2
            xp=x+k%4+((i//2)%2)*2
            raw[yp,xp]=65535
            spec.append(yp*W+xp)
    meta=np.array([1.0,1.0]+np.eye(3).ravel().tolist()+[3.0],'<f4')
    spec=np.asarray(spec,'<u4')
    data['forced_quad']={k:test(*t,raw,meta,spec) for k,t in tools.items()}
    check(data['forced_quad']['new']['repairs']==len(spec),'forced DPC failed')
    data['scope']='Actual 13b gallery repair path on archived local media, not installed. Synthetic case includes 4 patches per cell.'
    (OUT/'repair.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,record in data.items():
        if isinstance(record,dict):
            print(name, record['old']['repairs'],record['new'])


if __name__=='__main__':
    main()
