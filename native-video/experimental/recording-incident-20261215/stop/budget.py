"""Quantify opportunities for earlier STOP checks, not an on-device result."""
from pathlib import Path
import json,re,statistics
HERE=Path(__file__).resolve().parent
J=HERE.parents[3]/'local-verification/recording-incident-20261215'
buckets=['housekeeping','reap_and_load','power_and_usb','thermal_resume_duration',
         'storage_and_error','input','mode_and_catalog','publish']
def load():
    groups={}
    for case in ['u/u-compare/sup','u/u-sched/sup','u/u-stat2/sup','v/v-steady/sup',
                 'x/x-plain/sup','x/x-human/sup','y/qa-sup']:
        for r in (J/case).read_text().splitlines():
            row=re.fullmatch(r'(\d+\.\d+) rec_loop cs=(\d+) cumulative= ([0-9 ]+) job=(\w*)',r)
            if not row:continue
            t,cs,mid,job=row.groups()
            ends=[0,*map(int,mid.split()),int(cs)]
            assert len(ends)==len(buckets)+1 and ends==sorted(ends) and int(cs)>=75
            if t in groups:assert groups[t]==(job,ends)
            groups[t]=(job,ends)
    return groups
def run():
    rows=load()
    def report(group):
        vals=[[10*(b-a)for a,b in zip(m,m[1:])]for _,m in group]
        total=sum(map(sum,vals))
        return {k:dict(total_ms=sum(z),share_pct=round(sum(z)*100/total,2),peak_ms=max(z)) for k,z in zip(buckets,zip(*vals))}
    all_rows=list(rows.values())
    routine=[r for r in all_rows if not r[0]]
    result=dict(observed_loops=len(all_rows),steady_candidates=len(routine),
        scope='Only recorded cycles >=750 ms; cumulative read times in centiseconds. No direct button-latency or camera-speed measurement. Counts by bucket include scheduling.',
        all_slow=report(all_rows),end_without_job=report(routine))
    # A delivered STOP must still be confirmed by the existing producer.
    # An arrival after the normal read would otherwise miss this iteration.
    # Count only the observed portion of its wait up to loop completion:
    # exclude the following sleep, the entire next iteration and all IO work.
    prefix=[];late=[];peak=0
    for _,m in routine:
        # New check at the beginning and after publication; a third between
        # watch_system and watch_storage can cover the long status reads.
        # Uniform arrivals illustrate opportunity; not observed samples.
        for t in range(0,m[-1]):
            before=min(tick for tick in (m[5],m[-1]) if tick>=t)
            early=min(tick for tick in (m[3],m[5],m[7],m[-1]) if tick>=t)
            prefix.append((before-t)*10);late.append((early-t)*10)
            peak=max(peak,(before-early)*10)
    result['simulated_within_one_loop']={'scope':'Uniform 10ms grid. Downside of checking inputs and CPU contention excluded. Right-censored at end of each measured loop, not an actual latency.',
       'average_residual_ms_before':round(statistics.mean(prefix),1),
       'average_residual_ms_extra_checkpoints':round(statistics.mean(late),1),
       'max_synthetic_difference_ms':peak}
    print(len(all_rows),len(routine),result['simulated_within_one_loop'])
    (HERE/'wait-model.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':run()
