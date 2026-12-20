"""Numerical reference and offline DCTL, LUT, QSB, clipping-guard checks."""
import json
import sys
import tempfile
from pathlib import Path
import numpy as np
from host import HERE, ROOT, OUT, SRC, Host, sha

AUDIT = ROOT/'native-video/experimental/recovery-20261216/audit-hdr'
sys.path.insert(0,str(AUDIT))
import photo_bridge as pb


def f(x,k=.5,a=4.):
    # Independent form F = k+s*t*(1+a*t)/(1+a*t+a*t*t).
    t = np.maximum(x-k,0)/(1-k)
    return np.minimum(k,x)+(1-k)*t*(1+a*t)/(1+a*t*(1+t))


def old(x):
    d = np.maximum(x-.625,0)
    return np.minimum(x,.625)+d/(1+d/.375)


def reference(x,h):
    z = np.maximum(x.max(-1,keepdims=True),.5)
    return x * (f(z)**(1-h/4)*(16*f(z/16,.75))**(h/4)/z)


def codes(x,levels=255):
    return np.rint(np.clip(x,0,1)*levels).astype('i4')


def distinct(x,y):
    return [int(np.unique(y[(x>=s)&(x<=e)]).size) for s,e in [(1,2),(1,4),(1,16),(16,32)]]


def real_hlg(x,h):
    return pb.hlg(pb.mul(np.maximum(x,0),pb.M)*2**(-h))


def sweep(lib):
    grey = np.linspace(0,32,32*8192+1,dtype='f4')
    test = np.repeat(grey[:,None],3,axis=1)
    x = grey.astype('f8')
    exact,fast = lib.pairs(grey)
    np.testing.assert_allclose(exact,fast,atol=1e-5,rtol=0)
    np.testing.assert_allclose(x*exact[:,0],f(x),atol=2e-7,rtol=0)
    assert np.all(exact[grey<=.5]==[1,0]) and np.all(fast[grey<=.5]==[1,0])
    assert (np.diff(exact[:,1])>=0).all() and (np.diff(fast[:,1])>=0).all()
    results = dict(greySamples=len(grey),range=[0,32],step=1/8192,
                   lutMaxErrorScaleAndGain=np.max(abs(exact-fast),axis=0).tolist(),
                   comparisonBands=[[1,2],[1,4],[1,16],[16,32]],sdrGamma22={},hlg={})
    for name,peak in [('legacy',old(x)),('C2-0.4375',f(x,.4375)),('C2-0.5',f(x)),
                      ('C2-0.5625',f(x,.5625)),('C2-0.625',f(x,.625))]:
        q = codes(peak**(1/2.2))
        results['sdrGamma22'][name]=dict(codesAtHalfOneTwoFourEightSixteen=q[[4096,8192,16384,32768,65536,131072]].tolist(),
            distinct8=distinct(x,q),distinct10=distinct(x,codes(peak**(1/2.2),1023)))
    for h in (0,.5,1,2,3,4):
        lin,hlg = lib.dctls(test,h)
        expected = reference(test.astype('f8'),h)
        err = abs(lin-expected)/np.maximum(1,abs(expected))
        assert err.max()<6e-7
        target = real_hlg(expected,h)
        assert np.max(abs(hlg-target))<1e-6
        direct = codes(hlg[:,1],1023)
        assert np.diff(direct).min()>=0 and np.ptp(lin,axis=1).max()==0
        base = codes((grey*fast[:,0])**(1/2.2))
        gain = codes(fast[:,1])
        packed = codes(pb.hlg((base/255)**2.2*np.exp2(h*(gain/255-1))),1023)
        assert np.diff(packed).min()>=0
        old_pk = old(x)
        old_gain = codes(.25*np.log2(np.maximum(x,.625)/np.maximum(old_pk,.625)))
        old_hdr = codes(pb.hlg((codes(old_pk**(1/2.2))/255)**2.2 * np.exp2(h*(old_gain/255-1))),1023)
        results['hlg'][str(h)] = dict(directDistinct10=distinct(x,direct),pairedDistinct10=distinct(x,packed),
            legacyPairedDistinct10=distinct(x,old_hdr),maxPairVsDirect10=int(abs(packed-direct).max()),
            pairedCodesAtHalfOneTwoFourEightSixteen=packed[[4096,8192,16384,32768,65536,131072]].tolist(),
            maxDirectMathError=float(err.max()),minStepDirectAndPaired10=[int(np.diff(t).min()) for t in (direct,packed)])
    return results


def colors(lib):
    r = np.random.default_rng(1217)
    x = np.vstack((np.eye(3),1-np.eye(3),[[.18]*3,[.18,.1,.02],[.5,.2,-.12],[-.2,-.5,-.02]],
                   r.uniform(-.2,1,(25000,3)))).astype('f4')
    z = np.vstack((x,*[x*k for k in (2.,4.,8.,16.,32.)])).astype('f4')
    good = np.logical_and(z.min(-1)>=0,z.max(-1)>.5)
    normalized = z[good]/z[good].max(-1,keepdims=True)
    worst = 0.
    for h in (0,.125,.5,1,2,3.5,4):
        linear,hlg = lib.dctls(z,h)
        bypass,_ = lib.dctls(z,h,False)
        assert np.array_equal(z,bypass) and np.array_equal(z[z.max(-1)<=.5],linear[z.max(-1)<=.5])
        u = linear[good]/linear[good].max(-1,keepdims=True)
        worst = max(worst,float(np.max(abs(u-normalized))))
        np.testing.assert_allclose(hlg,real_hlg(reference(z.astype('f8'),h),h),rtol=0,atol=1e-6)
    assert worst<3e-7
    phases = np.array([[65535,8000,6000,8000],[6000,65535,65535,4000],[5500,6000,5500,65535],
                       [65535,65535,65535,11500],[7500,65535,65535,65535],[65535,6800,6000,65535],
                       [63000]*4,[65408]*4,[65535]*4],dtype='u4')
    rgb = np.array([[2,.1,.1],[.03,2,.1],[0,.1,3],[2,1.6,.1],[.1,2,3],[1.9,.01,2.2],
                    [2.5,1.4,.8],[3.,.4,1.5],[3.,.4,1.5]],dtype='f4')
    fade = np.empty(len(phases),'f4')
    lib.lib.guards(len(fade),rgb.ctypes.data,phases.ctypes.data,fade.ctypes.data)
    assert fade.tolist()==[0]*7+[1]*2
    return dict(inputCount=len(z),inGamutHighlights=int(good.sum()),maxNormalizedRatioError=worst,
                middleGreyLinear=float(lib.dctls(x[6:7],2)[0][0,0]),bypassExact=True,
                guardRedGreenBlueYellowCyanMagentaSafeAndTwoClipped=fade.tolist())


def offscreen(lib):
    # Render RGB8 + repeated gain8 through the archived OEM GL330 shader.
    # No on-device driver, panel or physical luminance claim.
    luts,meta = pb.read_luts()
    x = np.geomspace(.001,64,8192).astype('f4')
    colors = np.asarray([[1,1,1],[1,.42,.17],[.45,.15,1],[.1,.95,.88],
                         [.88,1,.66],[.97,.94,.9],[1,.001,.001],[0,.02,1]],'f4')
    sample = x[None,:,None]*colors[:,None,:]
    _,lut = lib.pairs(sample.max(-1))
    base = codes((sample*lut[...,0:1])**(1/2.2)).astype('f4')/255
    gain = np.repeat(codes(lut[...,1:2]).astype('f4')/255,3,axis=-1)
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        gl = pb.Host(Path(d))
        report=dict(shader=gl.meta,levels={},lut=meta['mp_pb_hdr']['sha256'])
        try:
            for h in (0,.5,1,2,3,4):
                packed = gl.run(base,gain,h,packing=8)
                target = pb.ref(base,gain,h)
                delta = pb.qerr(packed,target)
                # The highly saturated red test leaves blue close to zero
                # after P3 -> BT.2020 (7.1e-7 linear); the square-root toe
                # magnifies shader matrix rounding there. Report separately.
                regular = target >= 8/1023
                normal = pb.qerr(packed[regular],target[regular])
                assert normal<.03 and delta<.25 and np.diff(codes(packed[0,:,1],1023)).min()>=0
                t = luts['mp_pb_hdr'][1]
                rendered = gl.run(base,gain,h,t,packing=8)
                lutError = pb.qerr(rendered,pb.lookup(target,t))
                assert lutError<2.
                report['levels'][str(h)] = dict(maxShaderError10=delta,maxAboveCode8Error10=normal,
                                                maxShaderAndLutError10=lutError)
        finally:
            gl.r.finish()
    return report


if __name__=='__main__':
    lib=Host()
    out=dict(scope='Host math, actual DCTL formulas and Mac offscreen GL330. No Resolve or device measurement.',
             files={p.name:sha(p) for p in [HERE/'check.c',HERE/'curves.py',HERE/'x2v_rolloff.h',
                    SRC/'display_shoulder.h',*sorted(HERE.glob('*.dctl'))]},
             sweep=sweep(lib),colors=colors(lib),gl=offscreen(lib))
    (OUT/'curves.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(out['sweep']['hlg']['2'],out['gl']['levels']['2'])
