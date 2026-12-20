"""Predicted direct-site changes after decode. No file updates to any clip.
Compare the current isolated-spike rule with lower *experimental* cut-offs.
No source prediction at dependent sites; Bayer sample after compression only."""
from g50_map import *

def gate(folder,level):
    d=folder/str(level)
    d.mkdir()
    src=dh.OEM
    header=(src/'oem_spotmap.h').read_text()
    assert header.count('X2V_DPC_EXCESS = 2048')==1
    (d/'oem_spotmap.h').write_text(header.replace('X2V_DPC_EXCESS = 2048','X2V_DPC_EXCESS = '+str(level)))
    (d/'oem_spotmap.c').write_bytes((src/'oem_spotmap.c').read_bytes())
    t=d/'plan.c'
    t.write_text('''#include "oem_spotmap.h"
int predict(const uint16_t *p,const uint32_t *sites,unsigned count,uint16_t *after){
    struct x2v_dpc_patch plan[128];
    if(count>128||x2v_dpc_plan(p,3888,3888*2912,sites,count,plan))return -1;
    for(unsigned i=0;i<count;i++)after[i]=plan[i].armed?plan[i].value:p[sites[i]];
    return 0;
}
''')
    subprocess.run(['clang','-O2','-std=c11','-Wall','-Wextra','-Werror','-dynamiclib',
        t,d/'oem_spotmap.c','-o',d/'plan.dylib'],check=True)
    fn=c.CDLL(str(d/'plan.dylib')).predict
    fn.argtypes=[c.c_void_p,c.c_void_p,c.c_uint,c.c_void_p]
    fn.restype=c.c_int
    return fn

def replay(root,sites,code,n):
    path=root/Path((root/'clip').read_text().strip()).name
    y,x=np.divmod(sites.astype('i4'),3888)
    a=[]
    vals=np.empty(len(sites),'u2')
    for raw in dh.frames(path,n):
        diff=gap(raw,y,x)
        old=raw[y,x]
        columns=[diff]
        for k,f in code.items():
            assert not f(raw.ctypes.data,sites.ctypes.data,len(sites),vals.ctypes.data)
            assert np.array_equal(vals!=old,diff>=k)
            columns.append(diff-old+vals)
        a.append(columns)
    a=np.asarray(a)
    assert len(a)==n-2
    def stats(b):
        return dict(triggers=int(np.sum(b!=a[:,0])),locations=int((b!=a[:,0]).any(0).sum()),
          events={str(k):int((b>k).sum()) for k in (512,1024,2048)},
          still={str(k):int((np.min([np.median(row,axis=0) for row in np.array_split(b,3)],axis=0)>k).sum())for k in (512,1024,2048)})
    return {str(k):stats(a[:,i])for i,k in enumerate(['prior',*code])}
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as td:
        code={k:gate(Path(td),k)for k in (2048,1400,1024,768)}
        _,site=load_map()
        rows={}
        for name,root,n in [('dark',ARCHIVE,548)]+[(k,dh.BASE/'remaining-20261214/trial-j'/k,62)
                    for k in ['g3mf2','g3stretch','g3afplain']]:
            row=replay(root,site,code,n)
            rows[name]=dict(n=n-2,results=row)
            print(name,[(k,z['triggers'],z['locations'],z['still']['512'])for k,z in row.items()],flush=True)
        (OUT/'site-effects.json').write_text(json.dumps(rows,indent=2)+'\n')
