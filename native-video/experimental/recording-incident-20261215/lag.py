"""Quantify warning vs actual gap. No camera communication or logic changes.
Exploratory threshold fixed on Dec 15 before applying to the earlier archives.
Per-clip clock differences remove unknown offsets; no subtraction of absolute
timestamps belonging to two devices. Illustrates scheduling, not causation.
"""
from pathlib import Path
import json,collections
HERE=Path(__file__).resolve().parent
L=HERE.parents[2]/'local-verification'
dirs=[('discovery','recording-incident-20261215'),
      ('reference','remaining-20261214'),('reference','af-drive-20261214'),
      ('fast','full50-20261214')]
def score(v,fps,baseline):
    # The space between source timestamps and actual callback arrivals need
    # not have a known zero. Express relative lag in nanoseconds above a floor.
    a=[row['arrival_mono_ns']-row['source_us']*1000 for row in v]
    ref=sorted(a)[len(a)//100]
    tp=fp=fn=tn=0
    low=a[0]
    for i in range(2,len(v)):
        low=min(low,a[i-2])
        delay=a[i-2]-(low if baseline=='past_only' else ref)
        warn=delay*fps>=1000000000
        miss=v[i]['native_id']>v[i-1]['native_id']+1
        if warn and miss:tp+=1
        elif warn:fp+=1
        elif miss:fn+=1
        else:tn+=1
    return collections.Counter(dict(hit=tp,warning_no_gap=fp,gap_no_warning=fn,clean=tn,
           onset_gap_excluded=int(v[1]['native_id']>v[0]['native_id']+1),
           callbacks=len(v),clips=1,rejected=sum(bool(k.get('prepare_rc')) for k in v)))
def summarize(c):
    d=dict(c)
    t,f,n=c['hit'],c['warning_no_gap'],c['gap_no_warning']
    d['recall']=round(t/(t+n),4) if t+n else None
    d['precision']=round(t/(t+f),4) if t+f else None
    return d
def run():
    counts=collections.defaultdict(collections.Counter)
    exclude=collections.Counter()
    seen=set()
    for name,sub in dirs:
        for path in sorted((L/sub).rglob('frames.jsonl')):
            lines=path.read_bytes().splitlines()
            if not lines:exclude['empty']+=1;continue
            h=json.loads(lines[0])
            f=h.get('fps')
            if f not in (24,25,30,50) or f!=int(f):exclude['outside_rates']+=1;continue
            if h.get('coverage_partial') or h.get('overflow') or h.get('committed')!=len(lines)-1 or len(lines)<4:
                exclude['incomplete']+=1;continue
            rows=[json.loads(r)for r in lines[1:]]
            if any(not x.get('commit') or not x.get('arrival_mono_ns') or not x.get('source_us') for x in rows):
                exclude['incomplete']+=1;continue
            if any(x['native_id']>=y['native_id'] or x['source_us']>=y['source_us'] or
                   x['arrival_mono_ns']>=y['arrival_mono_ns'] for x,y in zip(rows,rows[1:])):
                exclude['sequence_order']+=1;continue
            key=(h['pid'],h['clip_begin_mono_ns'],rows[0]['native_id'],rows[-1]['native_id'])
            if key in seen:exclude['duplicate']+=1;continue
            seen.add(key)
            for model in ['whole_clip','past_only']:
                results=score(rows,f,model)
                counts[name,str(f),model].update(results)
                # A descriptive, outcome-selected split. Report both sides;
                # do not present them as independent validation.
                if f==30:
                    dense=results['hit']+results['gap_no_warning']>0.05*(len(rows)-2)
                    key='dense' if dense else 'sparse_or_none'
                    counts[name+'_'+key,str(f),model].update(results)
    report={'warning':'relative callback lag at i-2 >= one frame predicts an ID gap between i-1 and i; one trial per callback pair. Not a cause, and warning is not itself data loss.',
            'baseline':'whole_clip uses per-clip percentile 1; past_only uses strictly causal running minimum.',
            'split':'30fps descriptive only: dense when over 5 percent of scored transitions have missing source IDs. No tuning of the lag threshold or exclusion from full figures.',
            'selection':'Dec15 exploration vs Dec14 earlier archives. Historical tuning may cluster within a take. Do not interpret as independent events or compare across rate modes as if identical.',
            'excluded':dict(exclude),'sets':{'/'.join(k):summarize(v)for k,v in sorted(counts.items())}}
    (HERE/'callback-lag.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report['excluded'])
    for k,v in report['sets'].items():print(k,*[v[q]for q in ['clips','callbacks','hit','gap_no_warning','warning_no_gap','rejected']])
if __name__=='__main__':run()
