"""Short post-encode diagnostics only. No writes to an existing clip or per-body map."""
from ui_stage import HERE,WORK,ROOT
from pathlib import Path
import sys,json,numpy as np,subprocess
NEXT=HERE.parent/'next-20261215'
sys.path.insert(0,str(NEXT))
from g50_map import load_map,dh
sys.path.insert(0,str(HERE.parent/'full50-20261214'))
from movie_prefix import compact
def decode(p):
    with compact(p,4)as (path,count):
        assert count==4
        data=subprocess.check_output([str(dh.DEC),'-v','error','-xerror','-i',path,'-frames:v','4','-fps_mode','passthrough',
                                     '-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1'],timeout=24)
    return np.frombuffer(data,dtype='<u2').reshape(4,2912,3888)
def gap(a,y,x):
    # Avoid a synthetically rebuilt neighbour that itself includes this blue site.
    blue=(x%2==1)&(y%2==1)
    peak=np.maximum.reduce([a[:,y+np.where(blue&(y%6==dhit),j*2,j),x+i]
        for j,dhit in [(-2,1),(0,-1),(2,3)] for i in (-2,0,2) if i or j])
    return a[:,y,x].astype(np.int32)-peak
def stats(diff):
    return {str(k):{'hits':int((diff>k).sum()),'same_3_of_4':int(((diff>k).sum(0)>=3).sum())} for k in (256,512,1024,2048)}
def main():
    full,extra=load_map()
    y,x=np.divmod(full.astype(np.int32),3888)
    valid=(y>=4)&(y<2908)&(x>=2)&(x<3886)
    named=np.isin(full,extra)
    assert np.all(valid[named])
    y,x,named=y[valid],x[valid],named[valid]
    oy,ox=y[named],x[named]
    assert min(oy.min(),ox.min(),2911-oy.max(),3887-ox.max())>=12
    output={'scope':'Non-simultaneous dark field, first 4 encoded frames per clip. Not a dark cap or matched photometry. Count positives, no coordinates exported.',
            'oem_sites':int((~named).sum()),'body_sites':int(named.sum()),'results':{}}
    for fps in ('24','25','30'):
        for tag in ('z7','z8'):
            folder=WORK/tag/fps
            raw=decode(folder)
            clip=json.loads((folder/'check.json').read_text())
            diff=gap(raw,y,x)
            control=np.concatenate([gap(raw,oy+j,ox+i) for j,i in [(-6,0),(0,-6),(6,0),(0,6)]],axis=1)
            mask=np.all(np.stack([raw[:,oy+j,ox+i] for j in (-4,0,4) for i in (-2,2)])<=1024,axis=(0,1))
            stats6=dict(fps=int(fps),iso=clip['iso_range'],extra=stats(diff[:,named]),stock=stats(diff[:,~named]),
                control_4x=stats(control),dark_sites=int(mask.sum()),dark=stats(diff[:,named][:,mask]),
                mean=round(float(np.mean(raw[:,::8,::8])),3), source=clip['file'])
            output['results'][tag+'-'+fps]=stats6
            print(tag,fps,stats6['extra']['512'],stats6['dark_sites'],stats6['control_4x']['512'],flush=True)
    (WORK/'z8/residuals.json').write_text(json.dumps(output,indent=2)+'\n')
if __name__=='__main__':main()
