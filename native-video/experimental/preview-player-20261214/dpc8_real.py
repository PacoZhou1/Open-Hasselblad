"""Play previously acquired, complete PRR samples; publish aggregate counts only."""
from dpc8 import ROOT,HERE,SRC,adapt
from pathlib import Path
import numpy as np,ctypes as c,subprocess as sp,json,tempfile,shutil,sys
sys.path.insert(0,str(HERE.parent/'high-iso-20261213'))
import dark_holdout as dh
C=r'''
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include "display_dpc.h"
int replay(uint16_t *raw,const uint32_t *sites,size_t n,int scale,int *stat) {
    struct prr_dec d={.fva=raw,.width=X2V_DPC_W,.height=X2V_DPC_H,
        .stride=2*X2V_DPC_W,.frame_bytes=2*X2V_DPC_W*X2V_DPC_H};
    struct prr_dec_meta m={.wb_red=1.9521f,.wb_blue=2.3816f,.gain=1.327148f};
    struct prr_view v;
    if (n>X2V_DPC_MAX_SITES||(scale!=4&&scale!=8)) return -1;
    prr_view_setup(&v,&m,d.width,d.height,scale,0);
    const size_t bytes=(size_t)v.out_w*v.out_h*3;
    uint8_t *out=malloc(bytes),*ref=malloc(bytes),*initial=malloc(bytes);
    uint16_t *copy=malloc(d.frame_bytes);
    assert(out&&ref&&initial&&copy);
    memcpy(copy,raw,d.frame_bytes);
    memcpy(display_map.sites,sites,n*sizeof *sites);
    display_map.count=n;
    prr_view_rows(&v,raw,d.stride,out,0,v.out_h);
    memcpy(initial,out,bytes);
    size_t count=repair_display(&v,&d,out,&display_map);
    assert(!memcmp(raw,copy,d.frame_bytes));
    size_t changed=0;
    assert(!x2v_dpc_repair(copy,d.width,d.frame_bytes/2,sites,n,display_map.plan,&changed));
    assert(changed==count);
    prr_view_rows(&v,copy,d.stride,ref,0,v.out_h);
    stat[0]=(int)count;
    stat[1]=stat[2]=stat[3]=0;
    for(size_t i=0;i<bytes;i++){
        int e=abs((int)out[i]-ref[i]);
        if(e>stat[1])stat[1]=e;
        if(e)stat[2]++;
        if(initial[i]!=out[i])stat[3]++;
    }
    free(out);free(ref);free(initial);free(copy);return 0;
}
'''
def run():
    mapping=json.loads((dh.PRIV/'col-projected.json').read_text())
    sites=np.array(sorted(set(mapping[0])),dtype=np.uint32)
    assert len(sites)==5091
    report=dict(scope='Prior short camera recordings, 4 decoded frames per condition. Fixed WB and gain for display comparison only. No claim of playback throughput or complete removal of visible defects.',sites=len(sites),clips=[])
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);src=d/'src';shutil.copytree(SRC,src);adapt(src)
        helper=d/'check.c';helper.write_text(C);so=d/'check.so'
        sp.run(['cc','-shared','-fPIC','-std=c11','-DX2V_GALLERY_METADATA','-O2','-Wall','-Werror',
            '-I',src,helper,src/'prr_view.c',src/'oem_spotmap.c','-lm','-o',so],check=True)
        fn=c.CDLL(str(so)).replay
        fn.argtypes=[c.c_void_p,c.c_void_p,c.c_size_t,c.c_int,c.c_void_p]
        fn.restype=c.c_int
        for rate in (24,25,30):
            for mode in ('off','on'):
                path=dh.DARK/(str(rate)+'-'+mode+'.first-samples.mov')
                cases={4:[],8:[]}
                for img in dh.frames(path,6):
                    assert img.shape==(dh.H,dh.W) and img.flags.c_contiguous
                    for scale in cases:
                        a=(c.c_int*4)()
                        assert fn(img.ctypes.data,sites.ctypes.data,len(sites),scale,a)==0
                        assert a[1]<=(1 if scale==4 else 0),tuple(a)
                        cases[scale].append(tuple(a))
                assert all(len(x)==4 for x in cases.values())
                assert [x[0]for x in cases[4]]==[x[0]for x in cases[8]]
                count=sum(x[0]for x in cases[8])
                assert count>0 or mode=='on'
                data=dict(rate=rate,source_correction=mode,decoded_checked=4,planned_sites_total=count,
                     scale4_max_delta=max(x[1]for x in cases[4]),
                     scale8_max_delta=max(x[1]for x in cases[8]),
                     scale8_mismatch_count=sum(x[2]for x in cases[8]),
                     scale8_changed_components=sum(x[3]for x in cases[8]))
                report['clips'].append(data)
                print(rate,mode,count,data['scale8_changed_components'],data['scale8_max_delta'],flush=True)
    (HERE/'dpc8-real.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':run()
