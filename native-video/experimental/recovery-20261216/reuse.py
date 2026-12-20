"""Independent 50p experiment; preserve the trusted transform and histogram."""
from pathlib import Path
from switch import one
HERE = Path(__file__).resolve().parent
NEXT = HERE.parent/'next-20261215'
def rows():
    orig = (NEXT/'centered.h').read_text()
    body = orig[orig.index('static void mid_rows'):orig.index('#endif')]
    body = one(body,'static void mid_rows','static inline void reuse_rows')
    body = one(body,'''        if(r%6==5)mid_line(s,d,1,gain,seed);
        else mid_line(s,d,0,gain,seed);
        if(packet && x2v_hist_sample_row(packet,r)){''','''        if (r%6==3 && r+4<last) {
            // r, r+2 and r+4 belong to this worker. Read the 2 original
            // rows only once. Average before normalisation, not after.
            #pragma clang loop unroll_count(2)
            for(int x=0;x<3888;x+=8) {
                uint16x8_t t=vld1q_u16(s+x),u=vld1q_u16(s+15872+x);
                uint16x8_t a=vrhaddq_u16(t,u);
                vst1q_u16(d+x,mid_lin(t,gain,seed));
                vst1q_u16(d+7936+x,mid_lin(a,gain,seed));
                vst1q_u16(d+15872+x,mid_lin(u,gain,seed));
            }
            mid_line(s+3968,d+3968,0,gain,seed);
            mid_line(s+11904,d+11904,0,gain,seed);
            r+=4;
        } else if(r%6==5)mid_line(s,d,1,gain,seed);
        else mid_line(s,d,0,gain,seed);
    }
    if(packet)for(int r=first;r<last;r++) {
        const uint16_t *s=src+(32+r)*3968+16;
        if(x2v_hist_sample_row(packet,r)){''')
    return '#include "centered.h"\n'+body

if __name__=='__main__':
    import sys, tempfile, json, hashlib
    sys.path.insert(0,str(NEXT))
    import measure_rows as mr
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        mr.check_source(tmp)
        (tmp/'reuse.h').write_text(rows())
        src=(tmp/'check.c').read_text().replace('mid_rows(', 'reuse_rows(')
        src=one(src,'#include "centered.h"', '#include "reuse.h"')
        src=one(src,'if(!which)x2v_fused_rows(', 'if(!which)mid_rows(')
        (tmp/'check.c').write_text(src)
        receipt={'source':hashlib.sha256(rows().encode()).hexdigest(),'camera':False}
        for mode in ['address,undefined','thread','']:
            res=mr.check(tmp,mode)
            if not mode:res=mr.summarize(res)
            receipt[mode or 'host']=res
            print(res,flush=True)
        (HERE.parents[2]/'local-verification/recovery-20261216/reuse.json').write_text(json.dumps(receipt,indent=2)+'\n')
