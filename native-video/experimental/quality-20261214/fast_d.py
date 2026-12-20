"""D30 only: reuse the write-only encoder input, preserving the existing graph.
No 50p driver, no temporary profiler, no extra slots and no scheduler changes."""
from pathlib import Path

def patch(t,out,one,j):
    import sys,shutil
    src=Path(__file__).resolve().parent.parent/'full50-20261214'
    sys.path.insert(0,str(src))
    import row_plan
    assert 'MODE21_D30_V1' in t and 'x2v_frame_nr,1);' in t
    for h in ('row_ticket','row_dpc','dependents','input_dpc','local_mix'):
        shutil.copyfile(src/(h+'.h'),out/(h+'.h'))
    path=src.parent/'30fps-dynamic-rows-20261117q'
    hdr=Path(j['output']).parent/'priority_scope.h'
    if not hdr.exists():hdr=path/'priority_scope.h'
    (out/'priority_scope.h').write_text(one(hdr.read_text(),'atomic_chunks_32','rows32_tail8_local_dpc'))
    t=one(t,'#include "fused_nr.h"','#define X2V_FUSED_50_NR 1\n#include "fused_nr.h"')
    t=one(t,'static void oem_dpc_encode(uint16_t *raster, uint32_t frame)',
            'static void oem_dpc_encode(uint16_t *raster, uint32_t frame,const uint16_t *src,float black)')
    t=one(t,'oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4));','oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4),src,black);')
    t=one(t,'int rc=x2v_dpc_repair(raster,stride,stride*pre.g.height,dpc_sites,dpc_count,dpc_patch,&changed);',
            'int rc=g50_dpc(&pre,src,black,raster,stride,dpc_sites,dpc_count,dpc_patch,&changed);')
    t=one(t,'''x2v_refresh_dependents(raster,stride,stride*pre.g.height,
            dpc_sites,dpc_count,dpc_patch,TOOLS_FPS,pre.class_first);''',
            'g50_dependents(&pre,src,black,raster,stride,dpc_sites,dpc_count,dpc_patch);')
    return row_plan.patch(t,one)

def divide_c(t,out,one):
    import shutil
    src=Path(__file__).resolve().parent.parent/'full50-20261214'
    shutil.copyfile(src/'row_ticket.h',out/'row_ticket.h')
    mark='/* ---------- preprocess pool ---------- */'
    t=one(t,mark,'#include "row_ticket.h"\n'+mark)
    t=one(t,'    struct x2v_hist_packet *histogram_packet;\n} P =','    struct x2v_hist_packet *histogram_packet;\n    struct x2v_row_schedule schedule;\n} P =')
    key='static void part_rows(int part)\n{'
    a=t.index(key)
    b=t.index('static void *pool_worker',a)
    old=t[a:b]
    assert old.count('h * part / POOL_PARTS, h * (part + 1) / POOL_PARTS')==2
    assert 'x2v_frame_nr,0);' in old
    body=old.split('    int h = pre.g.height;\n')[1].split('\n}')[0]
    body=body.replace('h * part / POOL_PARTS, h * (part + 1) / POOL_PARTS','first,last')
    t=t[:a]+key+'''
    (void)part;
    unsigned first,last;
    while(x2v_rows_take(&P.schedule,pre.g.height,&first,&last)){
    '''+body+'''
    }
}

'''+t[b:]
    return one(t,'    P.pending = POOL_PARTS - 1;','    x2v_rows_reset(&P.schedule);\n    P.pending = POOL_PARTS - 1;')
