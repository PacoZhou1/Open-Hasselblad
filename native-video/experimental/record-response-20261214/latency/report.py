"""Do not subtract unsynchronised source and uptime clocks for pass/fail."""
import json,re,statistics
from candidate_latency import WORK,OUT

def times(folder):
    data=(folder/'sup').read_text()
    def at(p):
        matches=re.findall(r'^(\d+\.\d+) '+p,data,re.M)
        return float(matches[-1]) if matches else None
    j=at('job_start rec ')
    k=at('cmd .* start session=')
    s=at('cmd .* stop session=')
    t=at('job_start stop ')
    if None in [k,j,s,t] or not 0<=j-k<10 or not j<s<=t:return None
    with (folder/'frames.jsonl').open() as f:
        h=json.loads(next(f));r=json.loads(next(f))
    assert h['fps']==30 and r['callback_index']==0
    return dict(guard_to_launch_ms=round((j-k)*1000),stop_to_launch_ms=round((t-s)*1000),
        enabled_to_arrival_ms=round((r['arrival_mono_ns']-h['recording_enable_before_ns'])/1e6,3),
        enabled_duration_ms=round((h['recording_disable_after_ns']-h['recording_enable_before_ns'])/1e6,3))

def run():
    rows={}
    for f in sorted(WORK.glob('*/frames.jsonl')):
        if (f.parent/'sup').exists():
            r=times(f.parent)
            if r:rows[f.parent.name]=r
    keys=['guard_to_launch_ms','stop_to_launch_ms','enabled_to_arrival_ms']
    med={k:statistics.median(r[k] for r in rows.values()) for k in keys}
    v=dict(count=len(rows),median=med,samples=rows,
        scope='Historic test variants. Only compare timestamps from the same clock. Not results of the shortcut candidate.')
    print(len(rows),med)
    (OUT/'history.json').write_text(json.dumps(v,indent=2)+'\n')
if __name__=='__main__':run()
