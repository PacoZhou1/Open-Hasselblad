"""Compare decoded center and off-axis tiles; brightness discontinuities preclude a DR claim."""
from pathlib import Path
import sys,json
root=Path(__file__).resolve().parents[3]
D=root/'local-verification/full50-20261214'
E=root/'native-video/experimental/full50-20261214'
sys.path.insert(0,str(E.parent/'high-iso-20261213'))
from dark_holdout import frames,tail,DARK
import numpy as np
B=root/Path('local-verification/oem-dark-13b-20261213')
cases={str(i): (DARK/(str(i)+'-on.first-samples.mov'),DARK/(str(i)+'-on.sample-tail')) for i in [24,25,30]}
for k in ('control','v2'):cases[k]=(B/k/'trial.first.mov',B/k/'trial.sample-tail')
sys.path.insert(0,str(E))
from movie_prefix import compact
with compact(D/'ticketics',6) as (v,n):
 cases['G50']=(v,D/'ticketics/tail')
 assert n==6
 panels=[]
 out={}
 import cv2
 for k,(f,t) in cases.items():
  xs=list(frames(f,6))
  a=np.stack([np.stack([x[y:y+128,z:z+128] for y in [208,1300,2456] for z in [240,1728,3300]]) for x in xs]).astype(float)
  p=np.stack([x[16:2896,24:3864].reshape(45,64,60,64).mean((1,3)) for x in xs])
  m1=p.mean(0)
  qs=np.percentile(m1,[1,5,50,95,99])
  flat=np.percentile(p.std(0),[5,50,95])
  print(k,np.round(qs),np.round(flat),m1.max()/max(1,m1.min()),flush=True)
  png=(np.clip((m1-qs[0])/(qs[-1]-qs[0]),0,1)*255).astype(np.uint8)
  panels.append(np.repeat(np.repeat(png,3,axis=0),3,axis=1))
  delta=np.diff(a,axis=0)
  sig=1.04836*np.median(abs(delta-np.median(delta,axis=(-1,-2),keepdims=True)),axis=(0,2,3))
  m=tail(t)
  out[k]=dict(movie=f.name,meta=m,mean=round(float(a.mean()),3),med_sigma=round(float(np.median(sig)),3),tiles=np.round(sig,2).tolist())
  out[k]['p1_p5_p50_p95_p99']=qs.tolist()
  out[k]['block_sigma']=flat.tolist()
 cv2.imwrite(str(root/'local-verification/quality-20261214/panels.png'),np.block([panels[:3],panels[3:]]))
 (root/'local-verification/quality-20261214/sensitivity.json').write_text(json.dumps(out,indent=2))
