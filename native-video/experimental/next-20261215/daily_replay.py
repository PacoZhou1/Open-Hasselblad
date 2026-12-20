"""Counterfactual direct sites in old decoded clips with prior correction enabled.
All samples here have *already* passed encoding; use as residual diagnostics,
not proof the new firmware would encode exactly these values."""
from g50_map import *
sys.path.insert(0,str(HERE.parent/'quality-20261214'))
from crossrate import compact
import numpy as np
DAY=OUT.parent/'daily'
TRIAL=dh.BASE/'remaining-20261214/trial-j'
def evaluate(tag,sites,extra):
    d=TRIAL/tag
    m=json.loads((d/'meta.json').read_text())
    iso=int(dh.tail(d/'tail')['nativeVideoISO'])
    fps=m['fps']
    y,x=np.divmod(sites.astype('i4'),3888)
    mapped=np.isin(sites,extra)
    b=(x%2==1)&(y%2==1)
    dy=np.where(b&(y%6==1),-2,np.where(b&(y%6==3),2,0))
    mask=dy!=0
    assert min(y+dy)>=2 and max(y+dy)<2910
    data=[]
    with compact(d,12) as (path,n):
        assert n==12
        for raw in dh.frames(path,n):
            prior=gap(raw,y,x)
            peak=np.maximum.reduce([raw[y+j+np.where(dy==j,dy,0),x+i]for j in (-2,0,2)for i in (-2,0,2) if j or i])
            delta=raw[y,x].astype('i4')-peak
            strong=delta>=2048
            new=strong | ((iso>=800)&mapped&(peak<=1024)&(delta>=1024))
            assert np.array_equal(delta[~mask],prior[~mask])
            data.append([prior,delta,strong,new])
    v=np.array(data)
    def stats(which):
        direct,independent,strong,lowered=v[:,:,which].transpose(1,0,2)
        return dict(sites=int(which.sum()),unknown_or_weak=int(((direct>512).sum(0)>=8).sum()),
          gate2048=int(np.sum(direct>=2048)),independent2048=int(strong.sum()),
          guarded1024=int(lowered.sum()),still_independent=int((strong.sum(0)>=8).sum()),
          still_plus_shadow=int((lowered.sum(0)>=8).sum()),
          stable_512_remaining=int((((direct>512)&~lowered.astype(bool)).sum(0)>=8).sum()))
    return dict(fps=fps,iso=iso,frames=len(data),extra=stats(mapped),oem=stats(~mapped),
                affected_blue=stats(mask&mapped))

def run():
    full,extra=load_map()
    rows={}
    for tag in ['j24map','j25map','j30map','j30oem','g3afplain']:
        r=evaluate(tag,full,extra)
        rows[tag]=r
        print(tag,r['extra'],r['oem']['independent2048'],flush=True)
    (DAY/'residuals.json').write_text(json.dumps(dict(
        scope='10 post-encode frames per take. Eligibility estimates only; no thermal or highlight inference.',
        clips=rows),indent=2)+'\n')
if __name__=='__main__':run()
