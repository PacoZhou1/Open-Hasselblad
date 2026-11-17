from pathlib import Path
import json,hashlib,difflib
H=Path(__file__).resolve().parent;R=H.parents[4]
paths={'all':R/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder/prr_pre.c','class':R/'native-video/experimental/x2v-touch-tracking-20261110/bfm-ab/build/input-snapshot/native-video/experimental/x2v-bugfix-20261110/rx24trackingfused/prr_pre_classonly.c'}
def once(s,a,b):assert s.count(a)==1,(a,s.count(a));return s.replace(a,b,1)
receipts=[]
for kind,p in paths.items():
 base=p.read_text();s=base[base.index('struct lin {'):]
 s=s.replace('prr_pre_rows_scalar',f'x2v_observed_{kind}_rows_scalar').replace('prr_pre_rows(',f'x2v_observed_{kind}_rows(')
 s=s.replace('int row_begin, int row_end)','int row_begin, int row_end, struct x2v_hist_packet *packet)')
 s=s.replace('black, row_begin, row_end);','black, row_begin, row_end, packet);')
 # Original scalar expressions are kept exactly, only materialized once so the
 # observer can copy the same pre-normalization value after the image store.
 a=s.index('        if (class_row(p, r))');b=s.index('\n    }\n}',a)
 class_expr='(((uint32_t)s[x - two] + s[x + two] + 1) >> 1)' if kind=='all' else '(((p->g.x0 + x) & 1) ? (((uint32_t)s[x - two] + s[x + two] + 1) >> 1) : s[x])'
 replacement='''        int sample=x2v_hist_sample_row(packet,r);
        if (class_row(p, r)) {
            for (int x=0;x<p->g.width;x++) {
                uint32_t v=EXPR;
                d[x]=lin1(v,l);
                if(sample && (x&31)<2 && x-(x&31)+1<p->g.width) {
                    size_t at=((size_t)(r/32)*packet->columns+(unsigned)x/32)*4+(unsigned)(r&1)*2+(unsigned)(x&1);
                    packet->values[at]=(uint16_t)v;
                }
            }
        } else {
            for (int x=0;x<p->g.width;x++) {
                uint32_t v=s[x];d[x]=lin1(v,l);
                if(sample && (x&31)<2 && x-(x&31)+1<p->g.width) {
                    size_t at=((size_t)(r/32)*packet->columns+(unsigned)x/32)*4+(unsigned)(r&1)*2+(unsigned)(x&1);
                    packet->values[at]=(uint16_t)v;
                }
            }
        }
        x2v_hist_mark_row(packet,r);'''.replace('EXPR',class_expr)
 s=s[:a]+replacement+s[b:]
 old='''            for (int x = 0; x < p->g.width; x += 8)
                vst1q_u16(d + x, lin8(vld1q_u16(s + x), g, off));
            continue;'''
 new='''            if (!x2v_hist_sample_row(packet,r)) {
                for (int x = 0; x < p->g.width; x += 8)
                    vst1q_u16(d + x, lin8(vld1q_u16(s + x), g, off));
            } else {
                for (int x=0;x<p->g.width;x+=8) {
                    uint16x8_t observed=vld1q_u16(s+x);
                    vst1q_u16(d+x,lin8(observed,g,off));
                    if(!(x&31) && x+1<p->g.width) x2v_hist_put2(packet,r,x,vgetq_lane_u16(observed,0),vgetq_lane_u16(observed,1));
                }
                x2v_hist_mark_row(packet,r);
            }
            continue;'''
 s=once(s,old,new)
 # Preserve every original class-row prefetch, corrected-vector expression and
 # output store. Copy the corrected vector only after the original store.
 a=s.index('        /* Four streams outrun');b=s.index('\n    }\n#else',a);body=s[a:b]
 observed=once(body,'            vst1q_u16(d + x, lin8(m, g, off));','''            vst1q_u16(d + x, lin8(m, g, off));
            if(!(x&31) && x+1<p->g.width) x2v_hist_put2(packet,r,x,vgetq_lane_u16(m,0),vgetq_lane_u16(m,1));''')+'\n        x2v_hist_mark_row(packet,r);'
 s=s[:a]+'        if (!x2v_hist_sample_row(packet,r)) {\n'+body+'\n        } else {\n'+observed+'\n        }'+s[b:]
 prefix='''/* Generated observation-only variant; original object remains off fastpath. */
#include "fused_hist.h"
#include <math.h>
#if defined(__aarch64__) && !defined(X2V_FORCE_SCALAR)
#include <arm_neon.h>
#endif
#define PRR_RANGE 65279.0
#define PRR_PEDESTAL 256
'''
 s=s.replace('#if defined(__aarch64__)','#if defined(__aarch64__) && !defined(X2V_FORCE_SCALAR)')
 out=H/f'observed_{kind}.c';out.write_text(prefix+s)
 (H/f'observed_{kind}.diff').write_text(''.join(difflib.unified_diff((prefix+base[base.index('struct lin {'):]).splitlines(True),(prefix+s).splitlines(True),fromfile=str(p),tofile=out.name)))
 receipts.append(dict(profile=kind,source=str(p),source_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),candidate=out.name,candidate_sha256=hashlib.sha256(out.read_bytes()).hexdigest()))
# Reuse exactly the production black arithmetic and iteration order. Additional
# sampled OB stores are confined to the original first histogram pass.
base=paths['all'].read_text();a=base.index('float prr_pre_black(');b=base.index('\nstruct lin {',a);black=base[a:b].replace('float prr_pre_black(struct prr_pre *p, const uint16_t *src)','static float observed_black(struct prr_pre *p, const uint16_t *src, struct x2v_hist_packet *packet)')
black=once(black,'                h[s[x] >> 4]++;','''                uint16_t observed=s[x];
                h[observed >> 4]++;
                if ((y-p->g.ob_y0)%9==0) packet->ob[packet->nob++]=observed;''')
(H/'fused_pre.c').write_text('''#include "fused_hist.h"
#include <math.h>
#include <string.h>
#define PRR_HIST_BINS 4096
#define PRR_BLACK_WINDOW 32
'''+black+'''
float x2v_fused_black(const struct x2v_pre_ops*ops,struct prr_pre*p,const uint16_t*src,struct x2v_hist_packet*packet){
 if(packet && (!x2v_hist_validate_pre(packet,p)||packet->nob)){packet->invalid=1;return ops->black(p,src);}
 return packet?observed_black(p,src,packet):ops->black(p,src);
}
void x2v_fused_rows(const struct x2v_pre_ops*ops,const struct prr_pre*p,const uint16_t*src,uint16_t*dst,float black,int first,int last,struct x2v_hist_packet*packet){
 if(packet && !x2v_hist_validate_pre(packet,p)){packet->invalid=1;packet=NULL;}
 if(!packet){ops->rows(p,src,dst,black,first,last);return;}
 if(ops->class_all)x2v_observed_all_rows(p,src,dst,black,first,last,packet);
 else x2v_observed_class_rows(p,src,dst,black,first,last,packet);
}
''')
(H/'source-provenance.json').write_text(json.dumps(receipts,indent=2)+'\n');print('generated original-arithmetic observers')
