"""Offline test of competing Bayer footprints on the 100 MP OEM still.

The JPEG is already rendered. Undoing the sRGB curve and a colour matrix
produces only a proxy for a scene, never the original sensor measurements.
"""
from pathlib import Path
import json
import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2] / 'local-verification/remaining-20261214'
OUT = BASE / 'weave-sampling'
COMP = BASE / 'comparison'
PHOTO = BASE / 'reference/B0004389.JPG'
X, Y, W, H = 1660, 1410, 362, 316
MARGIN = 14
XYZ = np.array([[3.2404542,-1.5371385,-0.4985314],[-0.969266,1.8760108,0.041556],
                [0.0556434,-0.2040259,1.0572252]], np.float32)
Y_COEF = np.array([[.2126,.7152,.0722]], np.float32)
K = np.array([[0,-1,0],[-1,4,-1],[0,-1,0]],np.float32)/np.sqrt(20.)
CLIP = json.loads((COMP/'roomnew.json').read_text())
CAM = XYZ @ np.array(CLIP['matrix'], np.float32).reshape(3,3)
CAM = CAM @ np.diag(np.float32([CLIP['wb'][0],1,CLIP['wb'][1]])) * CLIP['gain']
GAIN = .62
cv2.setNumThreads(2)


def source():
    Image.MAX_IMAGE_PIXELS=130_000_000
    with Image.open(PHOTO) as im:
        assert im.size==(11656,8742) and im.getexif().get_ifd(34665)[40961]==1
        x0=round((X+W/2)*im.width/3888)-3*(W//2+MARGIN)
        y0=round((Y+H/2)*im.height/2912)-3*(H//2+MARGIN)
        bbox=(x0,y0,x0+3*(W+2*MARGIN),y0+3*(H+2*MARGIN))
        a=np.array(im.crop(bbox), np.float32)/255.
    lin=np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)
    return lin*GAIN,bbox


def encode(x):
    x=np.clip(x,0.,1.)
    c=np.where(x<.0031308,12.92*x,1.055*x**(1/2.4)-.055)
    return np.rint(c*255).astype('u1')


def high(a):
    return cv2.filter2D(a,cv2.CV_32F,K)[1:-1,1:-1]


def mad(v):
    return float(np.median(np.abs(v-np.median(v)))*1.4826)


def chroma(a):
    x=a.astype('f4')
    y=cv2.transform(x,Y_COEF)
    return y,np.stack([x[:,:,0]-y,x[:,:,2]-y],-1)


def metrics(a, truth=None):
    y,c=chroma(a)
    d={'Y50':float(np.median(y)),'Yhf':mad(high(y)),'Chf':mad(high(c))}
    # The p2 crops both start at y=1404; high() omits a one-pixel border.
    band=high(c)
    phase=[float(np.sqrt(np.mean(band[(j-1)%6::6]**2))) for j in range(6)]
    d.update({f'Chf_RMS_{j}':v for j,v in enumerate(phase)})
    d['adjacent_even_ratio']=(phase[0]+phase[4])/(2*phase[2]+1e-8)
    d['repaired_odd_ratio']=2*phase[5]/(phase[1]+phase[3]+1e-8)
    if truth is not None:
        yr,cr=chroma(truth)
        d['Y_mae']=float(np.abs(y-yr).mean())
        d['C_rms']=float(np.sqrt(np.mean((c-cr)**2)))
        d['C_p95']=float(np.percentile(np.sqrt(np.mean((c-cr)**2,axis=2)),95))
    return {k:round(v,4) for k,v in d.items()}


def paths():
    single=np.array([1.],np.float32)
    same3=np.array([1,0,1,0,1],np.float32)/3
    centre=np.array([1,0,2,0,1],np.float32)/4
    box=np.ones(3,np.float32)/3
    soft=cv2.getGaussianKernel(19,2.25,cv2.CV_32F).ravel()
    return {'point':(single,single),
            'x3_equal':(same3,single),'x3':(centre,single),
            'xy3_equal':(same3,same3),'xy3':(centre,centre),
            'box':(box,box),'x3_lowpass_y':(centre,soft),'lowpass_xy':(soft,soft)}


def green_guide(raw,x,y):
    """Synthetic ablation only: infer the missing row without using any of its sites."""
    out=raw.copy()
    cols=np.arange(2,raw.shape[1]-2)
    odds=cols[(cols+x)%2==1]
    evens=cols[(cols+x)%2==0]
    rows=np.arange(4,raw.shape[0]-4)
    r=rows[(y+rows)%6==5,None]
    s=raw.astype('f4')-256.
    def g_at(d,xx):
        return (s[r+d-1,xx]+s[r+d+1,xx])*.5
    # Odd columns at these neighbouring rows carry G in RGGB.
    g=(g_at(0,evens-1)+g_at(0,evens+1))*.5
    out[r,evens]=np.rint(g+256).astype('u2')
    ref=(g_at(-2,odds)+g_at(2,odds))*.5
    b=(s[r-2,odds]+s[r+2,odds])*.5
    # Local constant B:G ratio, gently limited near black.
    ratio=np.clip((g_at(0,odds)+64.)/(ref+64.),.25,4.)
    out[r,odds]=np.rint(np.clip(256.+b*ratio,0.,65535.)).astype('u2')
    return out


def mosaic(rgb,x,y):
    scene=cv2.transform(rgb,np.linalg.inv(CAM))
    scene=np.rint(np.clip(scene*65279+256,0,65535)).astype('u2')
    yy,xx=np.indices(scene.shape[:2])
    channel=((y+yy)%2+(x+xx)%2)
    return scene[yy,xx,channel]


def draw(rgb, x, y, repair):
    raw=mosaic(rgb,x,y)
    yy,xx=np.indices(raw.shape)
    if repair=='guide':
        raw=green_guide(raw,x,y)
    elif repair!='off':
        row=(yy+y)%6==5
        if repair=='blue':
            row &= (xx+x)%2==1
        v=(np.roll(raw.astype('i4'),2,axis=0)+np.roll(raw.astype('i4'),-2,axis=0)+1)//2
        raw[row]=v[row]
    cfa=[[cv2.COLOR_BayerRGGB2RGB_EA,cv2.COLOR_BayerGRBG2RGB_EA],
         [cv2.COLOR_BayerGBRG2RGB_EA,cv2.COLOR_BayerBGGR2RGB_EA]][y%2][x%2]
    dem=cv2.cvtColor(raw,cfa)
    return encode(cv2.transform((dem.astype('f4')-256.)/65279.,CAM))


def cases(scene,mode='x3',neutral=False,rggb=False):
    kx,ky=paths()[mode]
    if neutral:
        y=cv2.transform(scene,Y_COEF)
        scene=np.repeat(y[:,:,None],3,axis=2)
    filtered=cv2.sepFilter2D(scene,-1,kx,ky)
    pad=6
    # 18 vertically shifted samples cover the six output row classes and
    # three source-row offsets; cycle through the six horizontal CFA shifts.
    for dy in range(-9,9):
        dx=(5*dy+3)%6-3
        sy=3*(MARGIN-pad)+dy
        sx=3*(MARGIN-pad)+dx
        part=filtered[sy:sy+3*(H+2*pad):3,sx:sx+3*(W+2*pad):3].copy()
        x,y=1653-pad-int(rggb),1404-pad
        yield dict(raw=mosaic(part,x,y),truth=encode(part),x=x,y=y,dx=dx,dy=dy,
                   roi=(slice(pad,-pad),slice(pad,-pad)),linear=part)


def phases(scene,mode,neutral=False):
    for case in cases(scene,mode,neutral):
        dx,dy=case['dx'],case['dy']
        part,roi=case['linear'],case['roi']
        truth=case['truth'][roi]
        for repair in (('off','row','blue','guide') if mode=='x3' else ('off','row')):
            out=draw(part,case['x'],case['y'],repair)[roi]
            yield dx,dy,repair,out,truth


def simulate(scene,neutral):
    data={}
    name='neutral' if neutral else 'colour'
    for mode in paths():
        if neutral and mode not in ('x3','xy3_equal','x3_lowpass_y'):
            continue
        for dx,dy,repair,out,truth in phases(scene,mode,neutral):
            key=mode+'_'+repair
            scores=metrics(out,truth)
            ys,cs=chroma(truth)
            scores.update(coYhf=round(mad(high(ys)),4),coChf=round(mad(high(cs)),4))
            data.setdefault(key,[]).append(scores)
            if dx==dy==0 and mode in ('x3','xy3_equal','x3_lowpass_y','point'):
                if not neutral or mode=='x3':
                    assert cv2.imwrite(str(OUT/(name+'_'+key+'.png')),out[:,:,::-1])
                if mode=='x3' and repair=='off':
                    assert cv2.imwrite(str(OUT/(name+'_x3_cosited.png')),truth[:,:,::-1])
    summary={}
    for key,rows in data.items():
        summary[key]={k:np.round(np.percentile([r[k] for r in rows],[0,50,100]),3).tolist()
                      for k in rows[0]}
        s=summary[key]
        print(name,key,'Chf',s['Chf'],'C_rms',s['C_rms'],'Yhf',s['Yhf'],flush=True)
    return summary


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    scene,bbox=source()
    observed={k:metrics(cv2.imread(str(COMP/(k+'-p2.png')))[:,:,::-1])
              for k in ('photo','roomref','roomnew')}
    assert abs(observed['roomnew']['Chf']-7.006)<.001
    # A constant coloured field must retain its hue for all four CFA origins.
    patch=np.full((12,12,3),[.3,.2,.12],dtype='f4')
    for x in (0,1):
        for y in (0,1):
            assert np.max(np.abs(draw(patch,x,y,'row').astype(int)-encode(patch)))<=1
    report=dict(photo=PHOTO.name,bbox=bbox,gain=GAIN,measured=observed,
                matrix_source='roomnew',phase_summary='min,median,max of 18 offsets; joint shifts, not independent samples',
                kernel_x_y={k:[x.tolist(),y.tolist()] for k,(x,y) in paths().items()},
                colour=simulate(scene,False),neutral=simulate(scene,True))
    (OUT/'simulated.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
