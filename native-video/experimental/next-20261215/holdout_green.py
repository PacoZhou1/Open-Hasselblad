"""Hold out B samples from old stills; no hint from the hidden photosite."""
from green import *
import tifffile
def masked(source):
    old=source.copy()
    old[:,5:94:6,:]=((source[:,3:93:6,:].astype('i4')+source[:,7:97:6,:]+1)//2)
    obs=source.copy()
    obs[:,5:94:6,1::2]=0
    v=variants(obs,old,old[:,5:94:6,::2])
    obs[:,5:94:6,1::2]=65535
    check=variants(obs,old,old[:,5:94:6,::2])
    for key in v:assert np.array_equal(v[key],check[key])
    return v
def still(f):
    with tifffile.TiffFile(f) as t:
        p,=[k for k in t.pages[0].pages if k.shape==(8842,11904)]
        offset=p.dataoffsets[0]
    a=np.memmap(f,mode='r',shape=(8842,11904),offset=offset,dtype='<u2')
    cells=[]
    for y in range(258,8360,648):
        for x in range(300,11200,816):
            def phase(shift):return a[y:y+288:3,x+shift:x+shift+480:3].astype('f4')
            v=.25*(phase(-2)+2*phase(0)+phase(2))
            cells.append(np.clip(np.rint((v-4096)*65279./(64681-4096)+256),0,65535).astype('u2'))
    return np.stack(cells)

def report(a):
    v=masked(a)
    wb=json.loads((BASE/'meta.json').read_text())['wb']
    def targets(x):
        return x[:,5:94:6,8:-8].astype('f4')
    def decode(x):
        # Compare against rendering with the observed B restored, not
        # against a guessed greyscale target. CFA sampling remains undone.
        return render(x[:,None],wb,True)[:,0,...,:3]
    gt=targets(a)
    rgb=decode(a)
    def compare(candidate,base):
        output={}
        for key,b,c in [('green',base[...,::2],candidate[...,::2]),
                        ('blue',base[...,1::2],candidate[...,1::2])]:
            t=gt[...,::2] if key=='green' else gt[...,1::2]
            output[key]=dict(changed=int((c!=b).sum()),samples=int(t.size),before=rms(t-b),after=rms(t-c))
        return output
    errors={}
    ref=targets(v['vertical'])
    for label,p in v.items():
        x=decode(p)-rgb
        err=np.mean(x[...,1:]**2,axis=(1,2,3),dtype='f8')
        if label=='vertical':anchor=err
        stats=compare(targets(p),ref)
        stats.update(chroma=rms(x[...,1:]),y=rms(x[...,0]),tiles=len(err),
            worse=int(np.sum(err>anchor*1.0201)),better=int(np.sum(err<anchor*.9801)))
        errors[label]=stats
    return errors
if __name__=='__main__':
    files=sorted((HERE.parents[2]/'native-video/outputs/highres-source-20261011').glob('*/*.3FR'))
    assert len(files)==2
    results=[report(still(f))for f in files]
    for a in results:
        for k,v in a.items():print(k,v['chroma'],v['better'],v['worse'],v['blue']['changed'],v['blue']['after'])
    (OUT/'green-holdout.json').write_text(json.dumps(dict(scope='Still-based 3x monochrome-phase footprint simulation, B erased; not a live video.',
        source_frames=results),indent=2)+'\n')
