"""Separate vertical aliasing from periodic erasure and Bayer reconstruction."""
import json
import numpy as np
import cv2
from forward import source,COMP,OUT,Y_COEF,MARGIN,paths,phases,metrics,chroma


def band_info(y,scale):
    z=y[22*scale:272*scale,115*scale:265*scale]
    power=np.mean(np.abs(np.fft.rfft((z-z.mean(axis=0))*np.hanning(len(z))[:,None],axis=0))**2,axis=1)
    f=np.fft.rfftfreq(len(z),1./scale)
    keep=f>.055
    peak=float(f[np.argmax(power*keep)])
    return dict(peak=peak,period=round(1/peak,3),
                row_mean_response=round(float(np.cos(4*np.pi*peak)),4),
                fractions={str(t):round(float(power[f>t].sum()/power[keep].sum()),5) for t in (.15,.25,.5)})


def trim(y,lo,hi,axis):
    # Cosine taper ending exactly at the chosen Nyquist. Reflection reduces
    # FFT wrap edges and a 42-source-pixel guard is discarded by phases().
    a=np.moveaxis(y,axis,0)
    n=len(a)
    f=np.fft.rfftfreq(2*n,1./3)
    transfer=(1+np.cos(np.pi*np.clip((f-lo)/(hi-lo),0,1)))*.5
    ext=np.concatenate([a,a[::-1]],axis=0)
    z=np.fft.irfft(np.fft.rfft(ext,axis=0)*transfer[:,None],axis=0)
    return np.moveaxis(z[:n],0,axis).astype('f4')


def examine(scene):
    results={}
    for _,_,method,out,truth in phases(scene,'x3'):
        if method not in ('off','row'):
            continue
        d=metrics(out,truth)
        results.setdefault(method,[]).append(d)
    return {method:{k:np.round(np.percentile([r[k] for r in rows],[0,50,100]),3).tolist()
                       for k in ('Yhf','Chf','C_rms','Y_mae','adjacent_even_ratio')}
            for method,rows in results.items()}


def main():
    scene,_=source()
    table={}
    for tag in ['photo','roomref','roomnew']:
        x=cv2.imread(str(COMP/(tag+'-p2.png')))[:,:,::-1]
        table[tag]=band_info(chroma(x)[0],1)
    z=cv2.sepFilter2D(scene,-1,*paths()['x3'])
    m=MARGIN*3
    table['x3_linear_before_decimation']=band_info(cv2.transform(z,Y_COEF)[m:-m,m:-m],3)
    y=cv2.transform(scene,Y_COEF)
    rb=trim(y,.22,.25,0)
    # All cases are grey; all colour in the result is manufactured.
    sweep={
        'untouched':y,
        'vertical_0.5':trim(y,.46,.5,0),
        'vertical_0.25':rb,
        'both_0.25':trim(rb,.22,.25,1),
        'both_0.18':trim(trim(y,.14,.18,0),.14,.18,1),
        'single_0.112':np.tile((.20+.11*np.sin(2*np.pi*.112*np.arange(len(y))/3))[:,None],(1,y.shape[1]))
    }
    ablation={}
    for name,src in sweep.items():
        data=examine(np.repeat(src[:,:,None],3,axis=2).astype('f4'))
        ablation[name]=data
        print(name,{k: [r[k][1] for r in data.values()] for k in data['off']},flush=True)
    OUT.mkdir(parents=True,exist_ok=True)
    report=dict(vertical_spectrum=table, neutral_ablation=ablation)
    (OUT/'spectrum.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
