"""Summarize retained pairs; no camera inputs or playback state required."""
from pathlib import Path
import hashlib,json,platform
import numpy as np


def gain(z):
    return 100*(1-z[:,1]/z[:,0])


def stats(d):
    assert len(d)%24==0
    # Four complete rotations of six frames per block. Every frame is measured
    # twice A-first and twice B-first, with balanced output buffers.
    blocks=d.reshape(-1,24,2).sum(axis=1)
    g=gain(blocks)
    rng=np.random.default_rng(4921)
    trials=np.median(rng.choice(g,size=(20000,len(g)),replace=True),axis=1)
    return dict(median_ms=(np.median(d,axis=0)/1e6).round(6).tolist(),
                p95_ms=(np.percentile(d,95,axis=0)/1e6).round(6).tolist(),
                mean_gain_pct=round(float(100*(1-d[:,1].sum()/d[:,0].sum())),3),
                paired_median_gain_pct=round(float(np.median(gain(d))),3),
                blocks=len(blocks),block_median_gain_pct=round(float(np.median(g)),3),
                block_median_bootstrap_95_pct=np.quantile(trials,[.025,.975]).round(3).tolist())


def report(out):
    p=out/'paired.csv'
    a=np.loadtxt(p,delimiter=',',skiprows=1)
    assert a.shape==(2304,12)
    doc=dict(scope='Mac host CPU, preloaded 3888x2912 frames, matching A9 render pool and DPC. No camera FPS prediction.',
             order=['baseline','trial'],arch=platform.machine(),
             sha256=hashlib.sha256(p.read_bytes()).hexdigest(),threads={})
    for n in (1,3):
        b=a[a[:,1]==n]
        assert len(b)==1152
        assert np.all(b[:,4].reshape(-1,24).sum(axis=1)==12)
        doc['threads'][n]=dict(pairs=len(b),paint_and_dpc=stats(b[:,5:7]),
             paint=stats(b[:,7:9]),process_cpu=stats(b[:,10:12]),
             section_gains=[stats(z)['block_median_gain_pct'] for z in np.split(b[:,5:7],2)])
    (out/'summary.json').write_text(json.dumps(doc,indent=2)+'\n')
    return doc


if __name__=='__main__':
    report(Path(__file__).resolve().parents[4]/'local-verification/recovery-20261216/audit-play/draw8')
