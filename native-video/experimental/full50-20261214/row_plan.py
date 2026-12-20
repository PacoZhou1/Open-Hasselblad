"""Build option applied only to separately named G50 prototypes."""
def patch(c,one):
    c=one(c,'#include "dynamic_rows.h"','#include "row_ticket.h"')
    site='static struct x2v_dpc_patch dpc_patch[X2V_DPC_MAX_SITES];'
    c=one(c,site,'')
    c=one(c,'static void part_rows(int part)',site+'''
#include "row_dpc.h"
static struct g50_rlut lut;
static struct g50_rcount completed[POOL_PARTS];
static int local_plan;
static void part_rows(int part)''')
    c=one(c,'    unsigned first,last,rows=0,chunks=0;','''    struct g50_rcount slice={0};
    unsigned first,last,rows=0,chunks=0;''')
    c=one(c,'        rows+=last-first;chunks++;','''        if(local_plan) g50_row_apply(&lut,&pre,P.src,P.black,P.dst,dpc_sites,dpc_patch,first,last,&slice);
        rows+=last-first;chunks++;''')
    c=one(c,'    P.part_rows[part]=rows;', '    completed[part]=slice;\n    P.part_rows[part]=rows;')
    c=one(c,'    if (err) dpc_count=0;', '''    if (err) dpc_count=0;
    if (dpc_count && g50_index(&lut,dpc_sites,dpc_count))
        fprintf(stderr,"G50 row index rejected; using whole-map plan\\n");''')
    c=one(c,'    P.pending = POOL_PARTS - 1;','''    local_plan=lut.n && lut.n==dpc_count && atomic_load(&dpc_clip);
    P.pending = POOL_PARTS - 1;''')
    c=one(c,'    int rc=g50_dpc(&pre,src,black,raster,stride,dpc_sites,dpc_count,dpc_patch,&changed);','''    int rc=0;
    size_t count=0;
    for (unsigned k=0;k<POOL_PARTS;k++) {
        changed+=completed[k].changed; count+=completed[k].visited;
        rc|=completed[k].rc;
    }
    if(!local_plan || count!=dpc_count || rc)
        rc=g50_dpc(&pre,src,black,raster,stride,dpc_sites,dpc_count,dpc_patch,&changed);''')
    return c
