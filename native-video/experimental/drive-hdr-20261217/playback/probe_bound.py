"""Bound probe only. No binary from this test is part of either P or R."""
import json,tempfile,hashlib
from pathlib import Path
import numpy as np
from test_native_players import Player,NAMES,frames,BASE,W,H,digest
from guard import one

def filter8(src):
    f=src/'prr_view.c'
    s=f.read_text()
    name='static int rows8_neon('
    fn='''/* Each partial lane is a non-negative sum of two original 4x4
 * phase sums. If neither can exceed 4*64512, the old exact rerender
 * early-return is guaranteed. Both 8x8 arithmetic and DPC stay identical. */
static inline int maybe_hot(const uint32x4_t x[4][2]) {
    const uint32x4_t a=vmaxq_u32(x[0][0],x[0][1]);
    const uint32x4_t b=vmaxq_u32(x[1][0],x[1][1]);
    const uint32x4_t c=vmaxq_u32(x[2][0],x[2][1]);
    const uint32x4_t d=vmaxq_u32(x[3][0],x[3][1]);
    return vmaxvq_u32(vmaxq_u32(vmaxq_u32(a,b),vmaxq_u32(c,d)))>
           (uint32_t)(4.f*X2V_NEAR_LOW);
}
'''
    s=one(s,name,fn+name)
    for group in ('match_near_top8_group','m_top8_group'):
        call=f'{group}(v,base+8*x,sp,o,q4);'
        if call in s:s=one(s,call,'if(maybe_hot(part)) '+call)
    f.write_text(s)


def run():
    with tempfile.TemporaryDirectory(dir=BASE) as t:
        d=Path(t)
        p={k:Player(k[0],d/k,True,filter8 if k.endswith('_test') else None)
           for k in ('P','R','P_test','R_test')}
        raw=np.zeros((H,3968),'u2')
        info=dict(scope='Desktop three-worker AArch64 probe; unchanged sampling. Not included in native P/R.',source=digest(Path(__file__)),clips={})
        try:
            for name in NAMES:
                times={k:[] for k in p}
                for seq,idx,plane,meta in frames.sequence(name):
                    raw[:,:W]=plane
                    order=list(p)
                    j=seq%4
                    values={}
                    for k in order[j:]+order[:j]:
                        values[k]=p[k].paint(raw,meta)
                        times[k].append(int(p[k].time[0]))
                    for tag in ('P','R'):
                        a,b=values[tag],values[tag+'_test']
                        assert a[3]==b[3] and all(np.array_equal(x,y) for x,y in zip(a[:3],b[:3]))
                info['clips'][name]={k:np.percentile(np.array(v)/1e6,[50,95]).round(5).tolist() for k,v in times.items()}
                print(name,info['clips'][name],flush=True)
            info['all']={k:v.metrics() for k,v in p.items()}
            (BASE/'optional.json').write_text(json.dumps(info,indent=2)+'\n')
        finally:
            for v in p.values():v.lib.finish()


if __name__=='__main__':run()

