"""30p before/after at the same frame IDs. Never apply to saved material."""
from pathlib import Path
import numpy as np
import json,cv2,importlib.util
HERE=Path(__file__).resolve().parent
WORK=HERE.parents[2]/'local-verification'
BASE=WORK/'remaining-20261214/trial-j/w30raw'
OUT=WORK/'next-20261215'
def reader():
    mod=importlib.util.spec_from_file_location('weave',HERE.parent/'weave-decode-20261214/inspect_snapshot.py')
    w=importlib.util.module_from_spec(mod);mod.loader.exec_module(w)
    return w.camera_pair(BASE)

def variants(src,old,vertical):
    # Alter G only if the current sample exactly follows the known
    # pre-DPC vertical path. Explicit DPC positions must remain protected
    # by the real DPC pass in any future camera integration.
    iy=np.s_[...,5:94:6,::2]
    assert old.shape[-2:]==(96,160)
    raw=src[iy].astype('i4')
    stock=old[iy].astype('i4')
    test=(stock==vertical)&(raw>512)&(raw<64000)&(stock>512)&(stock<64000)
    direct=old.copy()
    direct[iy]=np.where(test,raw,stock)
    guided=old.copy()
    delta=np.asarray(raw-stock,dtype='f4')
    # Independent green evidence from four diagonal G sites on unaffected rows.
    z=src.astype('f4')
    def av(rows):
        side=z[...,rows,1::2]
        return (side+np.roll(side,1,axis=-1))*.5
    guess=.5*(av(slice(4,94,6))+av(slice(6,94,6)))
    guess[...,0]=stock[...,0]
    agree=np.maximum(0,np.abs(guess-stock)-np.abs(guess-raw))
    mix=np.minimum(1,agree/(64+np.sqrt(stock)*2))
    guided[iy]=np.rint(stock+np.where(test,mix*delta,0)).astype('u2')
    # Positive displacement in green while blue is left at the vertical
    # mean creates chroma even on a neutral stripe. Try the same local
    # luminance correction in B. Never use the anomalous raw B as truth.
    both=guided.copy()
    ib=np.s_[...,5:94:6,1::2]
    o=old[ib].astype('f4')
    g=stock.astype('f4')
    d=guided[iy].astype('f4')-g
    g=.5*(g+np.roll(g,-1,axis=-1))
    d=.5*(d+np.roll(d,-1,axis=-1))
    r=np.clip((o-256.)/np.maximum(g-256.,256.),0.,2.)
    d[...,0]=d[...,-1]=0
    predicted=(src[...,3:93:6,1::2].astype('f4')+src[...,7:97:6,1::2])*.5
    valid=(np.abs(predicted-o)<=1)&(o>512)&(o<64000)&(g>512)
    both[ib]=np.clip(np.rint(o+np.where(valid,r*d,0)),0,65535).astype('u2')
    # If the two adjacent, unaffected rows contain a coloured edge,
    # a correlated luminance transfer would erase real colour. Measure
    # vertical contrast in the *same physical direction* in G and B.
    up=src[...,3:93:6,:].astype('f4')
    dn=src[...,7:97:6,:].astype('f4')
    dg,dblue=(dn-up)[...,::2],(dn-up)[...,1::2]
    dg=.5*(dg+np.roll(dg,-1,axis=-1))*r
    def local(a):
        stack=a.reshape((-1,)+a.shape[-2:])
        return np.stack([cv2.GaussianBlur(b,(7,3),1.5) for b in stack]).reshape(a.shape)
    score=2.*local(dg*dblue)/(local(dg**2+dblue**2)+2*128**2)
    use=np.clip((score-.55)/.35,0,1)*valid
    use[...,0]=use[...,-1]=0
    careful=old.copy()
    for sel,weight in ((iy,np.minimum(use,np.roll(use,1,axis=-1))),(ib,use)):
        prev=old[sel].astype('f4')
        careful[sel]=np.rint(prev+(both[sel]-prev)*weight).astype('u2')
    return dict(vertical=old,original_G=direct,guarded_G=guided,paired_GB=both,coherent_GB=careful)

def render(raster,wb,edge):
    decoded=[]
    for packet in raster:
        frames=[]
        for tile in packet:
            q=cv2.cvtColor(tile,cv2.COLOR_BayerRGGB2RGB_EA if edge else cv2.COLOR_BayerRGGB2RGB)
            rgb=(q.astype('f4')-256)*np.array([wb[0],1,wb[1]],dtype='f4')
            r,g,b=cv2.split(rgb)
            y=.2126*r+.7152*g+.0722*b
            a=cv2.merge([y,r-g,b-g])
            smooth=cv2.GaussianBlur(a,(9,9),1.4)
            frames.append(np.concatenate([a,a-smooth],axis=-1)[8:88,8:152])
        decoded.append(np.stack(frames))
    return np.stack(decoded)
def rms(a):
    return round(float(np.sqrt(np.mean(np.square(a,dtype='f8')))),3)
def score(x):
    dx=np.diff(x,axis=0)
    return dict(Chf=rms(x[...,4:]),Yhf=rms(x[...,3]),Cjump=rms(dx[...,1:3]),Yjump=rms(dx[...,0]),
            tileChf=[rms(v[...,4:])for v in np.swapaxes(x,0,1)])
def compare(branch,base,wb):
    allowed=np.zeros_like(base,dtype=bool)
    allowed[...,5:94:6,::2]=True
    report={}
    for name,raster in branch.items():
        permits=allowed.copy()
        if name.endswith('_GB'):permits[...,5:94:6,1::2]=True
        assert not np.any((base!=raster)&~permits)
        report[name]={'samples_changed':int(np.count_nonzero(raster!=base))}
        for edge in (True,False):
            report[name]['edge' if edge else 'linear']=score(render(raster,wb,edge))
    return report
def actual():
    p=reader()
    assert not p['filter'].any()
    black=p['black'].astype('f8')[:,None,None,None]
    gain=np.floor(65279.*32768./(p['white'][:,None,None,None]-black)+.5)
    bias=np.maximum(0,np.floor(black*gain+.5)-(256<<15))
    def scaled(a):return np.clip(np.floor((a*gain-bias+16384.)/32768.),0,65535).astype('<u2')
    src=p['sample'][:,:,0].astype('f8');stock=p['sample'][:,:,1]
    vertical=scaled(np.floor((src[...,3:93:6,::2]+src[...,7:97:6,::2]+1)/2))
    assert np.array_equal(vertical,stock[...,5:94:6,::2])
    branch=variants(scaled(src),stock,vertical)
    wb=json.loads((BASE/'meta.json').read_text())['wb']
    return compare(branch,stock,wb)

def controls():
    y,x=np.mgrid[:96,:160].astype('f4')
    summaries=[]
    for angle in [0,22.5,45,67.5,90]:
        proj=x*np.cos(np.deg2rad(angle))+y*np.sin(np.deg2rad(angle))
        for freq in (.0625,.125,.176,.208,.245,.285,.36,.43):
            phases=np.arange(8).reshape(8,1,1,1)*.125
            signal=np.sin((freq*proj-phases)*2*np.pi).astype('f4')*6000
            for name,v in [('grey',(1,1,1)),('colour',(1,-.36,.55))]:
                truth=np.array(v,dtype='f4')*signal[...,None]+19000
                raw=truth[...,1].copy()
                raw[...,::2,::2]=truth[...,::2,::2,0]
                raw[...,1::2,1::2]=truth[...,1::2,1::2,2]
                raw=np.rint(raw+256).astype('u2')
                stock=raw.copy()
                stock[...,5:94:6,:]=((raw[...,3:93:6,:].astype('i4')+raw[...,7:97:6,:]+1)//2)
                b=variants(raw,stock,stock[...,5:94:6,::2])
                gt=truth[...,8:88,8:152,:]
                c=gt[...,[0,2]]-gt[...,1,None]
                yy=gt@np.array([.2126,.7152,.0722],dtype='f4')
                for edge in (0,1):
                    row=dict(angle=angle,cycles=freq,kind=name,edge=edge)
                    for branch,q in b.items():
                        a=render(q,[1.,1.],edge)
                        e=a[...,1:3]-c
                        row[branch]=dict(C=rms(e),Y=rms(a[...,0]-yy),temporal=rms(np.diff(e,axis=0)))
                    summaries.append(row)
    return summaries

def summary(q):
    out={}
    for n in ('original_G','guarded_G','paired_GB','coherent_GB'):
        out[n]={}
        for k in ('grey','colour'):
            rec=[r for r in q if r['kind']==k]
            a={}
            for metric in ('C','Y','temporal'):
                z=np.array([r[n][metric]/r['vertical'][metric] for r in rec])
                a[metric]=dict(n=len(z),min_med_max=np.percentile(z,[0,50,100]).round(4).tolist(),
                                worse=int(sum(z>1.01)),better=int(sum(z<.99)))
            out[n][k]=a
    return out
if __name__=='__main__':
    q=controls()
    result=dict(measured=actual(),controls=q,summary=summary(q))
    (OUT/'green.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['summary']['coherent_GB'],result['measured']['coherent_GB'])
