"""Offline check for the 90V ON/control/ON takes, X2V 20261219. Never opens USB."""
import argparse
import json
from pathlib import Path
import sys

import cv2 as cv
import numpy as np
from scipy.signal import butter, sosfiltfilt

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT/'native-video/experimental'
sys.path[:0] = [str(EXP/'drive-hdr-20261217/rolloff'), str(EXP/'recovery-20261216/audit-af')]
from host import read_frames
from response import Take, interp

BASE = ROOT/'local-verification/ibis-lenses-20261219/device'


def motion(a, b):
    p = cv.goodFeaturesToTrack(a, 800, .005, 10, blockSize=5)
    if p is None or len(p) < 40:
        raise ValueError('insufficient texture')
    opts = dict(winSize=(23, 23), maxLevel=3)
    q, ok, _ = cv.calcOpticalFlowPyrLK(a, b, p, None, **opts)
    r, back, _ = cv.calcOpticalFlowPyrLK(b, a, q, None, **opts)
    valid = (ok.ravel() & back.ravel()).astype(bool) & (np.linalg.norm((r-p)[:, 0], axis=1) < .45)
    # Center coordinates in full MOV pixels. Affine includes rolling shutter shear.
    center = np.array(a.shape[::-1], float) * .5
    u, v = [(x[valid, 0] - center) * 4. for x in (p, q)]
    mat, mask = cv.estimateAffine2D(u, v, ransacReprojThreshold=2.5)
    if mat is None or mask.sum() < 30:
        raise ValueError('insufficient consensus')
    keep = mask.ravel() > 0
    d = v[keep] - u[keep]
    return [*mat[:, 2], *np.median(d, axis=0), *mat[:, :2].ravel(), keep.sum(), len(u)]


def decode(folder, take):
    mov = folder/'capture.mov'
    assert mov.stat().st_size == int((folder/'size').read_text())
    with mov.open('rb') as f:
        f.seek(-32768, 2)
        assert f.read() == (folder/'tail').read_bytes()
    prev, out = None, []
    lut = np.minimum(np.sqrt(np.arange(65536))*1.3, 255).astype('uint8')
    for i, raw, _ in read_frames(mov):
        green = cv.addWeighted(raw[::2, 1::2], .5, raw[1::2, ::2], .5, 0.)
        frame = lut[cv.resize(green, None, fx=.5, fy=.5, interpolation=cv.INTER_AREA)]
        if prev is not None:
            out.append([i, *motion(prev, frame)])
        prev = frame
        if i % 150 == 0:
            print(folder.name, i, flush=True)
    assert len(out) == len(take.ft)-1
    np.savetxt(folder/'flow.csv', out, delimiter=',', fmt='%.9g',
               header='i,x,y,median_x,median_y,xx,xy,yx,yy,inliers,tracked')

def rms(m):
    return np.sqrt(np.mean(np.sum(m*m,axis=1)))


def fit(take, observed, control):
    # Use the first HALF of the control section only, never optimize on an ON interval.
    # A single lag aligns g(t) receive-clock samples to consecutive source frames.
    idx = np.flatnonzero(control)
    train, valid = np.array_split(idx, 2)
    best = None
    for lag in range(-150, 36):
        rotated = np.diff(interp(take.g, take.angle, take.ft + lag/1000), axis=0)
        v = rotated[train]
        a = np.column_stack([v, np.ones(len(v))])
        coef = np.linalg.lstsq(a, observed[train], rcond=None)[0]
        estimate = rotated @ coef[:3] + coef[3]
        err = rms((estimate - observed)[train])
        if best is None or err < best[0]:
            best = (err, lag, coef, estimate)
    _, lag, coef, estimate = best
    held = observed[valid]
    score = 1 - (rms((estimate - observed)[valid]) / rms(held - held.mean(0)))**2
    return estimate, dict(delay_ms=lag, gain=coef.round(5).tolist(), validation_r2=round(score,4))


def actuator_check(take, segs, correction):
    """Predict the image compensation, not the original hand shake.

    Fit on the first ON period only; reserve the second for validation.
    Times are relative to the receiver. Do not treat the fitted lag as motor delay.
    """
    train, _, test = segs
    best = None
    for offset in range(-60, 32):
        times = take.ft + offset * .001
        valid = (times[:-1] >= take.t[0]) & (times[1:] <= take.t[-1])
        assert valid[train | test].all()
        positions = interp(take.t, take.positions[:, :2], np.clip(times, take.t[0], take.t[-1]))
        delta = np.diff(positions, axis=0)
        coef = np.linalg.lstsq(delta[train], correction[train], rcond=None)[0]
        residual = delta @ coef - correction
        loss = rms(residual[train])
        if best is None or loss < best[0]:
            best = loss, offset, coef, residual
    _, offset, coef, residual = best
    target = correction[test]
    score = 1 - (rms(residual[test]) / rms(target - target.mean(0)))**2
    return dict(offset_ms=offset, empirical_px_per_unit=coef.round(5).tolist(),
                holdout_r2=round(score, 5), holdout_residual_px=round(rms(residual[test]), 4))


def analyze(take, data, trim=.85):
    assert not take.info['gap_after_s'] and len(data)==len(take.ft)-1
    assert np.array_equal(data[:, 0], np.arange(1,len(take.ft)))
    t = (take.ft[1:] + take.ft[:-1]) / 2
    assert np.max(abs(np.diff(take.ft)-1/30)) < .0001
    cuts = [e[0] for e in take.info['events'] if e[1]=='ack' and .1 < e[0] < t[-1]-.1]
    assert len(cuts) == 2
    edges = [0, *cuts, t[-1]]
    segs = [(t > lo+trim) & (t < hi-trim) for lo,hi in zip(edges, edges[1:])]
    obs = data[:,1:3]
    pred, result = fit(take, obs, segs[1])
    result['actuator'] = actuator_check(take, segs, obs - pred)
    result['frames'] = len(take.ft)
    result['min_inliers'] = int(data[:,9].min())
    result['consensus_p05'] = float(np.percentile(data[:,9]/data[:,10], 5).round(3))
    result['on_control_on_edges'] = edges
    result['bands'] = {}
    for name, band in [('total', None), ('slow', (.45,2)), ('fast',(3,11))]:
        x,y = pred,obs
        if band:
            sos = butter(3,band, btype='bandpass', fs=30, output='sos')
            x,y = (sosfiltfilt(sos, a, axis=0) for a in (pred,obs))
        result['bands'][name] = [
            dict(n=int(sel.sum()),in_px=round(rms(x[sel]),4),out_px=round(rms(y[sel]),4),
                 ratio=round(rms(y[sel])/rms(x[sel]),4)) for sel in segs]
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('clip', choices=['90a','90b'])
    ap.add_argument('--decode',action='store_true')
    args = ap.parse_args()
    folder = BASE/args.clip
    take = Take(folder/'motion.json')
    cv.setNumThreads(2)
    if args.decode:
        decode(folder,take)
    data = np.loadtxt(folder/'flow.csv', delimiter=',')
    result = analyze(take,data)
    encoded = json.dumps(result,indent=2,allow_nan=False)
    (folder/'optical.json').write_text(encoded+'\n')
    print(encoded)

