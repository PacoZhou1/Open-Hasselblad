"""Compare native-size renders and actual row phases. This never edits a MOV."""
from pathlib import Path
import io,sys,json,subprocess
import numpy as np,cv2
from PIL import Image,ImageCms
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'highiso-strong-20261214'))
from compare import XYZ,B,OUT,compact,dh
from spatial import REGIONS,cut,metrics,luminance,alignment,load
D=B/'weave'
TAGS=('roomref','roomfir','roomnew')
WEAVE=REGIONS['编织纹理']
def info(tag):return json.loads((OUT/(tag+'.json')).read_text())
def meta(tag):
    m=info(tag)
    return np.array(m['wb'],'f4'),(XYZ @ np.array(m['matrix'],'f4').reshape(3,3)).astype('f4'),m['gain']

def region(tag):
    saved=json.loads((OUT/'spatial.json').read_text())
    if tag not in saved:
        h,q=alignment(load('photo'),load(tag))
        assert q['error_med_px']<3
    else:h=np.asarray(saved[tag]['matrix'])
    x,y,w,z=WEAVE
    a,b=cv2.perspectiveTransform(np.array([[[x+w/2,y+z/2]]],'f4'),h)[0,0]
    return round(float(a)-w/2),round(float(b)-z/2),w,z

def read(tag,limit=12):
    x,y,w,h=region(tag)
    l,t=x//2*2-54,y//6*6-24
    right,bottom=l+w+112,t+h+56
    box=(slice(y-t,y-t+h),slice(x-l,x-l+w))
    assert l%2==t%6==0 and right<3888 and bottom<2912
    with compact(B/tag,12) as (path,n):
        assert n==12
        assert 3<=limit<=n
        for a in dh.frames(path,limit):
            yield a[t:bottom,l:right].copy(),box,y

def apple(tag):
    f=D/(tag+'-apple.png')
    if not f.is_file():
        if not (D/'decode').is_file():
            subprocess.run(['swiftc','-suppress-warnings',HERE/'decode.swift','-o',D/'decode'],check=True)
        with compact(B/tag,12) as (path,n):
            subprocess.run([D/'decode',path,f],check=True)
    with Image.open(f) as p:
        assert p.size==(3888,2912)
        x,y,w,h=region(tag)
        a=p.crop((x,y,x+w,y+h)).convert('RGB')
        icc=ImageCms.ImageCmsProfile(io.BytesIO(p.info['icc_profile']))
        return np.asarray(ImageCms.profileToProfile(a,icc,ImageCms.createProfile('sRGB')))

def mhc(z):
    # Malvar-He-Cutler 5x5 reference, RGGB convention. Healthy sites pass directly.
    Y,X=np.indices(z.shape); r=(Y%2==0)&(X%2==0); b=(Y%2==1)&(X%2==1)
    def sh(i,j):return np.roll(z,(i,j),(0,1))
    x=sh(0,1)+sh(0,-1); y=sh(1,0)+sh(-1,0)
    x2=sh(0,2)+sh(0,-2);y2=sh(-2,0)+sh(2,0)
    diag=sh(1,1)+sh(-1,-1)+sh(1,-1)+sh(-1,1)
    g=np.where(r|b,(4*z+2*(x+y)-x2-y2)*.125,z)
    h=(5*z+4*x-diag-x2+.5*y2)*.125
    v=(5*z+4*y-diag-y2+.5*x2)*.125
    d=(6*z+2*diag-1.5*(x2+y2))*.125
    return np.stack([np.where(r,z,np.where(b,d,np.where(Y%2==0,h,v))),
                     g,np.where(b,z,np.where(r,d,np.where(Y%2==1,h,v)))],-1)

def render(tag,raw,how):
    wb,m,gain=meta(tag)
    if how=='mhc':
        z=raw.astype('f4')-256.
        z[::2,::2]*=wb[0];z[1::2,1::2]*=wb[1]
        a=mhc(z)
    else:
        code={'linear':cv2.COLOR_BayerRGGB2RGB,'edge':cv2.COLOR_BayerRGGB2RGB_EA}[how]
        a=cv2.cvtColor(raw,code).astype('f4')-256.
        a[:,:,0]*=wb[0];a[:,:,2]*=wb[1]
    x=np.clip(cv2.transform(a,m*(gain/65279.)),0.,1.)
    return np.rint(255*np.where(x<.0031308,12.92*x,1.055*np.power(x,1/2.4)-.055)).astype('u1')

def measure(a,top):
    # Avoid the dark background, outer chair contour and fine compression border.
    # Area fixed in crop coordinates across decoders, never selected by colour.
    y,x=np.indices(a.shape[:2]);mask=(x>=75)&(x<292)&(y>=23)&(y<265)
    lum=luminance(a)
    cbcr=a[:,:,[2,0]].astype('f4')-lum[:,:,None]
    high=cbcr-cv2.GaussianBlur(cbcr,(0,0),2)
    delta=(high**2).mean(2)
    l=(lum-cv2.GaussianBlur(lum,(0,0),2))**2
    def rms(v,m=mask):return round(float(np.sqrt(v[m].mean())),3)
    d=dict(color=rms(delta),bright=rms(l),p95=round(float(np.percentile(np.sqrt(delta[mask]),95)),3),
           by_phase=[rms(delta,mask&((y+top)%6==i)) for i in range(6)],**metrics(a))
    return d
def save(name,a):
    assert cv2.imwrite(str(D/(name+'.png')),a[:,:,::-1])

def audit():
    D.mkdir(exist_ok=True)
    data={}
    for tag in TAGS:
        (raw,box,y),=read(tag,3)
        pictures={k:render(tag,raw,k)[box] for k in ('edge','mhc','linear')}
        pictures['apple']=apple(tag)
        if tag!='roomfir':
            original=cv2.imread(str(OUT/(tag+'-p2.png')))[:,:,::-1]
            assert np.max(abs(original.astype(int)-pictures['edge']))<=1
        rows={}
        for k,img in pictures.items():
            save(tag+'-'+k+'-crop',img)
            m=measure(img,y);rows[k]=m
            print(tag,k,m['color'],m['bright'],m['by_phase'])
        # Check for an arithmetic signature surviving the codec. Work on the
        # original sampled planes, before any interpolation in this test.
        v=raw.astype('f4')
        target=box
        diff=abs(v-.5*(np.roll(v,2,0)+np.roll(v,-2,0)))[target]
        yy,xx=np.indices(diff.shape);x=region(tag)[0]
        residual={}
        for dx in [0,1]:
            s=[round(float(np.median(diff[((yy+y)%6==dy)&((xx+x)%2==dx)])),2) for dy in [1,3,5]]
            residual['GB'[dx]]=s
        print('row residual 1/3/5',residual)
        data[tag]=dict(region=region(tag),displays=rows,odd_row_median_residual=residual)
    (D/'audit.json').write_text(json.dumps(data,indent=2)+'\n')

if __name__=='__main__':audit()
