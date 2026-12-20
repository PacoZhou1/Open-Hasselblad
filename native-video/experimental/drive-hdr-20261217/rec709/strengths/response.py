"""Design an SDR-only highlight family based on the neutral axis of ARRI's LogC4 -> Rec.709 D65 65-cube.
ARRI source page: https://www.arri.com/en/learn/image-science/log-c . Never apply AWG4 transforms to X2V sensor RGB.
"""
import hashlib,json,sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
out=ROOT/'local-verification/drive-hdr-20261217/rec709-strengths'
assert (out/'ARRI-reference.zip').exists()
from scipy.interpolate import PchipInterpolator as Pchip
import zipfile,io
z=zipfile.ZipFile(out/'ARRI-reference.zip')
b=z.read(next(x for x in z.namelist() if 'Rec709-D65_v1_65.cube' in x))
g=np.loadtxt(io.BytesIO(b),skiprows=1)[np.arange(65)*4291]
neutral=Pchip(np.arange(65)/64,g[:,1])
def logc(x):return (np.log2(262128./117.45*x+64.)-6.)*(928./1023./14.)+95./1023.
def arri(x):return neutral(np.clip(logc(x),0,1))
def oet(x):return np.where(x<.018,x*4.5,1.099*x**.45-.099)
def d2(x):return np.where(x>.625,.625+np.maximum(x-.625,0)/(1+np.maximum(x-.625,0)/.375),x)
K=.20
Ref=arri(K);Yk=oet(K)
fac=(1-Yk)/(1-Ref)
der=float(neutral.derivative()(logc(K))*(928/1023/14)/np.log(2)*(K/(K+64*117.45/262128)))
G=.45*(Yk+.099)/(fac*der)
def toned(x,g,h=.14):
 u=np.maximum(np.log(np.maximum(x,K)/K),0)
 b=K*np.exp(g*u+(G-g)*h*(-np.expm1(-u/h)))
 y=Yk+fac*(arri(b)-Ref)
 return np.where(x<K,oet(x),y)
def grades(x):
 d=oet(d2(x));m=toned(x,.95)
 return np.stack([d, .50*d+.50*m, m, toned(x,.642)],axis=-1)

def inv709(v):
    return ((v+.099)/1.099)**(1/.45)
def table():
    # Work in output-linear D2 ratios. Relative shoulder reserve runs
    # from 0 at the protected knee to 1 at infinite incident light.
    u=np.arange(65537)/65536
    y=K+(1-K)*u
    x=np.where(y<=.625,y,.625+.375*(y-.625)/np.maximum(1-y,1e-10))
    v=grades(x)[:,1:]
    # Above 12x nominal white, extend smoothly rather than clipping at the cube boundary.
    # These shots are below that knot; protects arbitrarily hot future signals.
    a0=grades(np.array([12.]))[0,1:]
    k=(grades(np.array([12.00012]))[0,1:]-a0)/.00001/(1-a0)
    v[x>12]=1.-(1.-a0)*(12./x[x>12,None])**k
    val=(inv709(v)-K)/(1-K)
    val[0,:]=0;val[-1,:]=1
    assert ((val[1:]-val[:-1])>0).all()
    assert (val[:,:-1]>=val[:,1:]-1e-10).all() and (val<=u[:,None]+1e-10).all()
    return np.ascontiguousarray(val,'f4')
if __name__=='__main__':
    v=table()
    samples=[0.,.04,.09,.18,.20,.25,.3,.36,.45,.5,.625,.72,.9,1.,1.5,2.,3.,4.,6.,8.,12.]
    x=np.array(samples)
    code=grades(x)
    assert (code[x<=K]==code[x<=K,:1]).all()
    doc=dict(source='https://www.arri.com/en/learn/image-science/log-c',transfer='ARRI LogC4 Specification 4.1',
             neutralReference='ARRI_LogC4-to-Gamma24_Rec709-D65_v1_65.cube',
             referenceSha=hashlib.sha256(b).hexdigest(),samples=samples,official_ire=(100*arri(x)).round(3).tolist(),
             columns=['D2','01','02','03'],ire=(100*code).round(3).tolist(),monotonicNodes=len(v))
    (out/'curves.json').write_text(json.dumps(doc,indent=2)+'\n')
    print('Neutral ramp: locked to 0.20 and monotone, 1.0:',100*grades(np.array([1.])))
