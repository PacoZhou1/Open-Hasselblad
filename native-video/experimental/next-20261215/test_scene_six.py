"""Full, temp-only 3FR shaped stress inputs; no publishing of the original imagery."""
from scene_six import *
import sys,hashlib
def checks():
    results={}
    for i,p in enumerate(sorted((m.ROOT/'native-video/outputs/highres-source-20261011').glob('*/*.3FR'))):
        with tempfile.TemporaryDirectory()as td:
            paths=list(frames(p,Path(td),(-1)**i,sigma=4+8*i))
            def case(label):
                r=evaluate(paths)
                results[f'{i}_{label}']=r
                print(i,label,r['rc'],r['error'],flush=True)
            case('stationary')
            if i:continue
            a=np.memmap(paths[4],dtype='<u2',mode='r+',offset=2318592,shape=(8742,11904))
            # Away from the 9 pose regions. No changes to the real reference.
            region=a[2880:3136,6464:6720]
            base=region.copy()
            for tag,slices in [('red',(slice(None,None,2),slice(None,None,2))),
                               ('blue',(slice(1,None,2),slice(1,None,2))),
                               ('all',(slice(None),slice(None))),
                               ('small',(slice(32,80),slice(32,80))),
                               ('speck',(slice(12,14),slice(12,14)))]:
                region[slices]=np.where(base[slices]>=30000,5000,60000)
                a.flush()
                case(tag)
                region[:]=base
            a.flush()
            del a
    return results
if __name__=='__main__':
    out=checks()
    for key,r in out.items():
        assert (r['rc']==0)==key.endswith(('stationary','speck')),(key,r)
        if not r['rc']:
            dx=-1 if key.startswith('1_') else 1
            fitted=np.asarray([list(map(float,t.split()[2:4])) for t in r['estimate'] if t.startswith('pose')])
            expected=np.asarray([(0,-1),(dx,0),(dx,-1),(.5*dx,-.5),(.5*dx,-1.5)])
            error=float(np.linalg.norm(fitted-expected,axis=1).max())
            assert error<.1
            r['max_error_px']=round(error,5)
    record=dict(source='Two still scenes with applied shifts; diagnostic only',results=out,
                binary=hashlib.sha256((OUT/'auto6-host').read_bytes()).hexdigest())
    (OUT/'scene.json').write_text(json.dumps(record,indent=2)+'\n')
