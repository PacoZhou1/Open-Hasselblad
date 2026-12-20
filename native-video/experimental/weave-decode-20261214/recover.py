"""Host investigation of the 30p row already reconstructed by the stock video extension.

No phase from the intentionally withheld row is used to predict it. Keep every
other sample bit-identical. Input is a local decompanded RGGB block in U16 units,
with its top-left at (even x, y divisible by 6). Not a camera build.
"""
from audit import TAGS,read,render,measure,save,meta,D,HERE
from spatial import luminance
import sys,cv2,numpy as np,json
sys.path.insert(0,str(HERE.parent/'weave-sampling-20261214'))
from colour_guard import compare,mean_row
from forward import paths,source,mosaic,encode,chroma
def reconstruct(raw,phase=5,policy='bounded'):
    assert phase in (2,5) and policy in ("bounded","stock","free")
    assert raw.dtype==np.uint16 and raw.ndim==2 and raw.shape[1]>=98 and len(raw)>8
    idx=np.arange(phase,len(raw)-2,6)
    # An even-length local crop whose origin is an even x and y%6=0.
    assert raw.shape[1]%2==0
    z=raw.astype('f4')-256.
    c=phase%2; g=1-c
    def x(a,d):return np.roll(a,-d,axis=1)
    def h(a):return .5*(x(a,1)+x(a,-1))
    def at(a):return (h(a)*9-.5*(x(a,3)+x(a,-3)))*.125
    def mean(a):return cv2.GaussianBlur(a,(15,1),4.)
    def sat(a):return np.clip(a,0,1)
    up=z[idx-2];dn=z[idx+2]
    far=(up+dn)*.5
    near=(z[idx-1]+z[idx+1])*.5
    new=far.copy()
    if policy!='stock':
        # Do not include the unknown central row in the local colour model.
        a,b=up[:,c::2],dn[:,c::2]
        u,v=at(up)[:,c::2],at(dn)[:,c::2]
        am=mean((a+b)/2);um=mean((u+v)/2)
        var=mean((u*u+v*v)/2)-um*um
        var_b=mean((a*a+b*b)/2)-am*am
        cov=mean((a*u+b*v)/2)-am*um
        var=np.maximum(var,0);var_b=np.maximum(var_b,0)
        cgf=at(near)[:,g::2]
        r=np.clip((am+32)/(um+32).clip(min=32),0,2)
        if policy=='bounded':
            w=sat((cov/np.sqrt((var+4096)*(var_b+4096))-.75)/.2)
            slope=cov/(var+4096)
            ratio=(slope+.015)/(r+.015)
            # Dissimilar chromatic contrast: abstain, even for a high correlation.
            w*=sat((ratio-.4)*3)*sat((1.8-ratio)*2)
            w*=sat((np.minimum(um,am)-96)/256)
            # On a vertical sinusoid, the finite differences over ±1 and ±2
            # have ratio 2*cos(2*pi*f). Opposite slopes are a warning for
            # vertical detail beyond the colour sampling limit. Stay with
            # the old repair when they disagree or noise obscures direction.
            d1=(z[idx+1]-z[idx-1])[:,c::2]
            d2=v-u
            co=mean(d1*d2)/np.sqrt((mean(d1*d1)+4096)*(mean(d2*d2)+4096))
            w*=sat((co-.1)/.65)
            w=mean(w)
            r=np.clip(r,0.,1.6)
        delta=(near-at(far))[:,c::2]
        new[:,c::2]+=r*delta
        new[:,g::2]=cgf
        if policy=='bounded':
            for p in [c,g]:
                lr=up[:,p::2]; rr=dn[:,p::2]
                grad=mean(abs(x(lr,1)-lr)+abs(x(rr,1)-rr))
                vgrad=mean(abs(lr-rr))
                alpha=mean(sat((vgrad+32)/(grad+32)-.7)*w)
                result=(cv2.GaussianBlur(new[:,p::2],(5,1),.85)-far[:,p::2])*alpha+far[:,p::2]
                mask=np.ones((1,5),np.uint8)
                new[:,p::2]=np.clip(result,cv2.erode(np.minimum(lr,rr),mask),cv2.dilate(np.maximum(lr,rr),mask))
    # Retain the old interpolation in a guard wider than every horizontal dependency.
    out=raw.copy()
    out[idx]=((raw[idx-2].astype('i4')+raw[idx+2]+1)//2).astype('u2')
    out[idx,48:-48]=np.floor(np.clip(new[:,48:-48]+256.5,0,65535)).astype('u2')
    return out,idx

def repaired(raw):
    return reconstruct(raw)[0]

def rms(arr):
    return round(float(np.sqrt(np.mean(np.square(arr.astype('f4'))))),4)

def temporal(seq):
    # No attempt at motion compensation. Only for still-scene footage,
    # or for a synthetic residual with known ground truth.
    pairs=[chroma(a) for a in seq]
    return dict(color_rms=rms(np.diff([c for y,c in pairs],axis=0)),
                brightness_rms=rms(np.diff([y for y,c in pairs],axis=0)))

def real(tag):
    cases={};history={};errors={}
    for n,(frame,roi,y) in enumerate(read(tag)):
        rows,idx=reconstruct(frame)
        # All samples not in the six-row grid must be untouched; the input
        # to the estimator must make no use of the measured row itself.
        scrubbed=frame.copy();scrubbed[idx]=0
        assert np.array_equal(rows,repaired(scrubbed))
        assert np.array_equal(rows[np.arange(len(frame))%6!=5],frame[np.arange(len(frame))%6!=5])
        for method in ('stock','bounded','free'):
            result,k=reconstruct(frame,2,method)
            e=abs(result[k,24:-24].astype('f4')-frame[k,24:-24])
            errors.setdefault(method,[]).append(float(e.mean()))
        for method,raw in [('original',frame),('bounded',rows)]:
            for code in ['edge','mhc','linear']:
                name=method+'-'+code
                pic=render(tag,raw,code)[roi]
                m=measure(pic,y)
                cases.setdefault(name,[]).append([m['color'],m['bright']])
                history.setdefault(name,[]).append(pic)
                if not n and method=='bounded':
                    save(tag+'-'+name,pic)
    assert len(history['original-edge'])==10
    return {'masked_RG_row_mae':{k:round(float(np.median(v)),2) for k,v in errors.items()},
            'display':{k:dict(hf_colour_luma=np.median(v,axis=0).round(3).tolist(),**temporal(history[k]))
                       for k,v in cases.items()}}

def moving():
    # Subpixel movement, one still pixel per frame (approx. 1/3 video line).
    a,_=source()
    f=cv2.sepFilter2D(a,-1,*paths()['x3'])
    results={}
    for name,step in [('vertical',(0,1)),('horizontal',(1,0)),('pan',(1,-3))]:
        vals={'stock':[],'bounded':[]}
        for i in range(-6,7):
            x0=24+i*step[0];y0=24+i*step[1]
            tile=f[y0:y0+328*3:3,x0:x0+374*3:3]
            truth=encode(tile)
            a=mosaic(tile,0,0);a[5::6]=0
            for method,v in [('stock',mean_row(a)),('bounded',repaired(a))]:
                rgb=render('roomnew',v,'mhc')
                vals[method].append((rgb.astype('f4')-truth)[12:-12,18:-18])
        results[name]={k:temporal(v) for k,v in vals.items()}
    return results

def main():
    D.mkdir(exist_ok=True)
    stats={'camera_modified':False,'simulated':compare({'stock':mean_row,'bounded':repaired}),
           'movement_residual':moving(),'real':{}}
    print(stats['movement_residual'],flush=True)
    for tag in TAGS:
        r=real(tag);stats['real'][tag]=r
        print(tag,r['masked_RG_row_mae'],r['display']['original-mhc'],r['display']['bounded-mhc'],flush=True)
    (D/'recover.json').write_text(json.dumps(stats,indent=2)+'\n')
if __name__=='__main__':main()
