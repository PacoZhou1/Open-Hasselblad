"""Synthetic shifts on real 3FR texture, with negative controls. Local only."""
from preflight import *
from audit import RAW,HERE
import scipy.ndimage as nd

def case(source,dx,mode,seed=9626):
    rng=np.random.default_rng(seed)
    # Explicit schedule, independent of the preflight comparison function.
    steps=np.array([(0.,0.),(0.,-1.),(dx,0.),(dx,-1.),(.5*dx,-.5),(.5*dx,-1.5)])
    if mode=='order':steps[[1,2]]=steps[[2,1]]
    if mode=='duplicate':steps[4]=steps[5]
    if mode=='wrong_y':steps[:,1]*=-1
    if mode=='offset':steps[4]+=np.array([.25,.18])
    for i,src in enumerate(source):
        origin=[cv2.GaussianBlur(v,(0,0),1.1) for v in src]
        if mode=='flat' or (mode=='one_column' and i%3):origin=[np.full_like(v,5500) for v in src]
        group=[]
        for j,(x,y) in enumerate(steps):
            if mode=='local' and i==4 and j==4:x+=.6
            if mode=='shake' and j==4:x+=.12*(i-4)
            frame=np.asarray([nd.shift(v,(y*.5,x*.5),order=3,mode='reflect') for v in origin],dtype=np.float32)
            frame+=rng.standard_normal(frame.shape,dtype=np.float32)*4
            if mode=='occlusion' and i==4 and j==3:frame.fill(5000)
            group.append(frame)
        yield group

def run():
    paths=sorted(RAW.glob('still-reference-*/B*.3FR'))
    assert len(paths)==2
    def crops(f):return [planes(p) for p in patches(open_raw(f))]
    ref=crops(paths[0]);other=crops(paths[1])
    cases={}
    for dx,mode in [(1,'regular'),(-1,'reverse_x'),(1,'order'),(1,'duplicate'),(1,'wrong_y'),
                    (1,'offset'),(1,'flat'),(1,'local'),(1,'shake'),(1,'one_column'),(1,'occlusion')]:
        r=check(case(ref,dx,mode))
        print(mode,r['usable'],r['reason'],round(r.get('max_mismatch',0),3),round(r.get('max_disagreement',0),3),flush=True)
        cases[mode]=r
    cases['alternating_two']=check(([u,v]*3 for u,v in zip(ref,other)))
    cases['second_texture']=check(case(other,1,'holdout',seed=1117))
    for name,r in cases.items():
        if name in ('regular','reverse_x','second_texture'):
            assert r['eligible'] and r['dx']==(-1 if name=='reverse_x' else 1) and r['max_mismatch']<.10,(name,r)
        else:assert not r['eligible'],(name,r)
    try:actual([paths[0]]*6)
    except ValueError:pass
    else:raise AssertionError('one file reused')
    (HERE/'preflight.json').write_text(json.dumps(dict(mode='host / synthetic translations on two historical still textures, no physical Auto6',cases=cases),indent=2)+'\n')
if __name__=='__main__':run()
