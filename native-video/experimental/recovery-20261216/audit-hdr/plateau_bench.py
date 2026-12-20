"""Same inputs, alternating order, repeatable per-frame relative costs."""
import itertools
import json
import random
import tempfile
import time
from pathlib import Path
import numpy as np
from pause_check import ROOT,MOTION,OUT,Renderer,frames,compact
from plateau import phase_flat,motion_match,renderers
import phase_guarded
import phase_three


def measure(engines,x,p):
    rng=random.Random(1216)
    names=list(engines)
    orders=list(itertools.permutations(names))
    for name in names:
        engines[name].draw(x,p,8)
    timings=[];cpu=[]
    for _ in range(4):
        rng.shuffle(orders)
        for order in orders:
            item={};core={}
            for name in order:
                cpu_start=time.thread_time_ns()
                start=time.perf_counter_ns()
                engines[name].draw(x,p,8)
                item[name]=(time.perf_counter_ns()-start)/1e6
                core[name]=(time.thread_time_ns()-cpu_start)/1e6
            timings.append([item[k] for k in names])
            cpu.append([core[k] for k in names])
    data=np.array(timings)
    rel=data/data[:,0:1]
    cpu=np.array(cpu);ratios=cpu/cpu[:,0:1]
    return dict(trials=len(timings),results={
        k:dict(median_ms=round(float(np.median(data[:,i])),4),
               paired_cpu_p25_median_p75=np.round(np.percentile(ratios[:,i],[25,50,75]),4).tolist(),
               paired_ratio_p25_median_p75=np.round(np.percentile(rel[:,i],[25,50,75]),4).tolist())
        for i,k in enumerate(names)})


def main(three=False):
    report=dict(scope='Mac single-thread 8x display routine incl. original DPC. All 24 ordering permutations, four rounds. Ratios to A9 within each group; no FPS inference.',
                scenes={},digests={})
    with tempfile.TemporaryDirectory(dir=OUT) as name:
        tmp=Path(name)
        engines={'A9':Renderer(tmp)}
        candidates=dict(exact=motion_match,flat=phase_flat)
        if three:candidates['three']=phase_three
        else:candidates['guarded']=phase_guarded
        for k,r,h in renderers(tmp,candidates):
            engines[k]=r
            report['digests'][k]=h
        for i,x,p in frames(MOTION/'frames-subset.mov',[None,124]+[None]*7):
            report['scenes']['motion124']=measure(engines,x,p)
        for take in ('roomref','roomnew','roomfir'):
            src=ROOT/'local-verification/remaining-20261214'/take
            d=tmp/take;d.mkdir()
            for a in ['clip','tail','size','meta.json',next(src.glob('*.part')).name]:
                (d/a).write_bytes((src/a).read_bytes())
            with compact(d,12) as (movie,n):
                for i,x,p in frames(movie,[0]+[None]*(n-1)):
                    report['scenes'][take]=measure(engines,x,p)
    (OUT/('plateau-bench-three.json' if three else 'plateau-bench.json')).write_text(json.dumps(report,indent=2)+'\n')
    print(report)


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--three',action='store_true')
    main(cli.parse_args().three)
