"""Measure the impact of testing against a non-independent interpolated row."""
from g50_map import *
def sample(d,n,site):
    q=dh.tail(d/'tail')
    iso=int(q['nativeVideoISO'])
    y,x=np.divmod(site.astype('i4'),3888)
    dy=np.where(y%6==1,-2,np.where(y%6==3,2,0))
    influenced=dy!=0
    raw=[]
    idx=np.where(influenced)[0]
    for a in dh.frames(d/Path((d/'clip').read_text().strip()).name,n):
        center=a[y,x].astype('i4')
        orig=gap(a,y,x)
        high=np.maximum.reduce([a[y+j+np.where(dy==j,dy,0),x+i] for j in (-2,0,2)for i in (-2,0,2) if j or i])
        new=center-high
        mask=(new>=1024)&(high<=1024)&(iso>=800) | (new>=2048)
        raw.append(np.stack([orig,new,mask]))
    v=np.asarray(raw)
    prior=v[:,0]
    triggers=v[:,2]!=0
    still=np.min([np.median(b,axis=0) for b in np.array_split(prior,3)],axis=0)>512
    return dict(n=len(v),iso=iso,affected=int(influenced.sum()),affected_bright=int((still&influenced).sum()),
        above_2048=[int((v[:,k,idx]>=2048).sum())for k in range(2)],
        above_1024=[int((v[:,k,idx]>=1024).sum())for k in range(2)],
        original_events=int((prior>=2048).sum()),shadow_independent=int(triggers.sum()),
        changes=int((triggers!=(prior>=2048)).sum()))
if __name__=='__main__':
    _,sites=load_map()
    r={tag:sample(folder,n,sites)for tag,folder,n in [('dark',ARCHIVE,548)]+[(k,dh.BASE/'remaining-20261214/trial-j'/k,62)
         for k in ['g3mf2','g3stretch','g3afplain']]}
    print(r)
    (OUT/'ancestry.json').write_text(json.dumps(r,indent=2)+'\n')
