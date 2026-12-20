"""Only actual clips and observed UI events. No full-decode or physical-latency claims."""
from pathlib import Path
import sys,json,statistics
HERE=Path(__file__).resolve().parent
J=HERE.parents[2]/'local-verification/recording-incident-20261215'
def read(p):return json.loads(p.read_text())
def capture(path):
    h,*rows=map(json.loads,(path/'frames.jsonl').read_text().splitlines())
    m=read(path/'meta.json')
    assert not h['coverage_partial'] and h['committed']==m['seen']==len(rows)
    assert all(x['commit']==1 for x in rows)
    seen=rows[-1]['native_id']-rows[0]['native_id']+1
    gaps=[dict(next=r['native_id'],n=r['native_id']-p['native_id']-1,
               offset_s=round((p['source_us']+1e6/m['fps']-rows[0]['source_us'])/1e6,3))
          for p,r in zip(rows,rows[1:]) if p['native_id']+1!=r['native_id']]
    assert len(rows)+sum(v['n'] for v in gaps)==seen
    reject=[dict(frame=r['native_id'],rc=r['prepare_rc'],at_s=round((r['arrival_mono_ns']-h['recording_enable_before_ns'])/1e9,3))
            for r in rows if r['prepare_rc']]
    assert m['frames']+m['dropped']+m['lost']==m['seen'] and m['error']==0
    a=sorted(x['prepare_elapsed_us']/1000 for x in rows if not x['prepare_rc'])
    return dict(first_prepare_ms=round(rows[0]['prepare_elapsed_us']/1000,3),fps=m['fps'],span=seen,callbacks=m['seen'],written=m['frames'],upstream=gaps,prepare_failures=reject,
                reported_drop=m['dropped'],reported_lost=m['lost'],write_max_ms=m['write_ms_max'],
                pre_mean_ms=round(statistics.mean(a),2),pre_p95_ms=round(a[int(.95*len(a))],2),
                pre_over_period_pct=round(100*sum(x>1000/m['fps'] for x in a)/len(a),1),
                frames_above_period_are_not_dropped_frames=True,
                bytes_per_second=round(m['bytes']/m['seconds']),gain=[m.get('gain_first'),m.get('gain_last')])
def physical(d):
    events=read(d/'screen.json')['events']
    presses=[e['t'] for e in events if e['e']=='shutter' and e['d']['source']=='forwarded' and e['d']['accepted']]
    assert len(presses)==2
    red=[e['t'] for e in events if e['e']=='badge' and e['d']['text'].startswith('REC') and presses[0]<=e['t']<presses[1]]
    faults=[e['t']-presses[0] for e in events if e['e']=='fresh' and not e['d']['fresh'] and presses[0]<=e['t']<presses[1]]
    assert red
    return dict(capture(d),accepted_to_REC_badge_ms=red[0]-presses[0],supervisor_stale_ms_from_press=faults,
                first_badges=[{'ms':e['t']-presses[0],'display':e['d']['text']} for e in events
                    if e['e']=='badge' and e['d']['text'].startswith('REC') and presses[0]<=e['t']<presses[1]][:4])
def run():
    result={'scope':'same body, different times and take lengths, not pixel-identical illumination; timing starts at accepted event; drop counters do not include upstream gaps',
      'physical':{'14h':physical(J/'compare-14h/physical'),'T':physical(J/'t/body')},
      'automatic':{'14h':capture(J/'compare-14h/h-compare/1'),'T':capture(J/'t/acceptance/30'),
            **{name:capture(J/'u'/name/'1') for name in ['u-compare','u-sched','u-stat2']}}}
    for name in ['v','w','x','y','z']:
        for k in ['24','25','30']:
            f=J/name/'acceptance'/k
            if (f/'frames.jsonl').exists():result['automatic'][name.upper()+k]=capture(f)
    result['automatic']['V_steady']=capture(J/'v/v-steady/1')
    for name in ('x-plain','x-human'):
        result['automatic'][name]=capture(J/'x'/name/'1')
    for name in ('w','x','y','z'):
        for x in ('body','cold'):
            d=J/name/x
            if all((d/f).is_file() for f in ('meta.json','screen.json','frames.jsonl')):
                result['physical'][name.upper()+'_'+x]=physical(d)
    (HERE/'comparison.json').write_text(json.dumps(result,indent=2)+'\n')
    for group in ['physical','automatic']:
        for name,r in result[group].items():
            print(group,name,r['written'],r['span'],r.get('accepted_to_REC_badge_ms'),r['upstream'],r['prepare_failures'])
if __name__=='__main__':run()
