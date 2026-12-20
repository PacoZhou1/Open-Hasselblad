"""Measure repeatable site residuals without outputting any per-camera positions."""
from residuals import *
def pct(x):return np.percentile(x,[10,50,90],method='nearest').astype(float).tolist()if x.size else []
def analyze():
    sites,extra=load_map()
    y,x=np.divmod(sites.astype(np.int32),3888)
    keep=(y>=20)&(y<2892)&(x>=20)&(x<3868)
    y=y[keep];x=x[keep];all_sites=sites.astype(np.int32);sites=all_sites[keep]
    addon=np.isin(sites,extra)
    masks={'all':~addon,'even':~addon&(x%2==0)&(y%2==0),
           'blue-dependent':~addon&(x%2==1)&((y%6==1)|(y%6==3)),
           'green':~addon&(x%2!=y%2),'blue-synthetic':~addon&(x%2==1)&(y%6==5),'extra':addon}
    stats={}
    assert len(sites)==sum(mask.sum() for label,mask in masks.items() if label!='all')
    for tag in ('z7','z8'):
        clips=[]
        for mode in ['24','25','30']:
            data=decode(WORK/tag/mode)
            subsets=[]
            for j,i in [(0,0),(12,12),(-12,-12),(12,-12),(-12,12)]:
                if i or j:
                    # Ignore control coordinates in the real map.
                    overlap=np.isin(sites+j*3888+i,all_sites)
                else:overlap=np.zeros_like(x,dtype=bool)
                diff=gap(data,y+j,x+i)
                diff[:,overlap]=-65536
                subsets.append(diff)
            clips.append(subsets)
        stats[tag]=np.stack(clips)
    return stats,masks
def summarize(stats,masks):
    out={}
    for name,mask in masks.items():
        r=out[name]={'sites':int(mask.sum())}
        hit={}
        for tag,values in stats.items():
            a=values[:,:,:,mask]
            z=(a>512).sum(axis=2)>=3
            b=z.all(axis=0)
            r[tag]={'per_rate':z[:,0].sum(1).tolist(),'all_rates':b.sum(1).tolist(),'peak':pct(a[:,0,:,:][:,:,b[0]])}
            hit[tag]=b[0]
        new=hit['z8']&~hit['z7']
        r['new']=int(new.sum());r['both']=int((hit['z8']&hit['z7']).sum())
        r['previous_at_new']=pct(stats['z7'][:,0,:,:][:,:,mask][:,:,new])
        print(name, r['z7']['all_rates'],r['z8']['all_rates'],r['both'],r['previous_at_new'])
    return out
if __name__=='__main__':
    (WORK/'z8/groups.json').write_text(json.dumps(summarize(*analyze()),indent=2)+'\n')
