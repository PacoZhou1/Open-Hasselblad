"""Host audit. Reject samples spanning a restart or a different mode."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
J=HERE.parents[2]/'local-verification/recording-incident-20261215/z'
def metrics(x):
    return dict(start=x[0],low=min(x),high=max(x),end=x[-1],change=x[-1]-x[0])
def run():
    rows=[json.loads(r)for r in (J/'standby-mem.jsonl').read_text().splitlines()]
    assert len(rows)>=2
    p=list(rows[0]['processes'])
    live=[x for x in rows if 'cpu_all' in x]
    assert len(live)>1 and len(p)==4
    assert all(x['context']=='viewfinder' and list(x['processes'])==p for x in rows)
    assert all(x['key']=='1' and x['seq']==1 for x in live)
    a,b=live[0],live[-1]
    dt=b['seconds']-a['seconds']
    assert dt>0
    count=sum(b['cpu_all'])-sum(a['cpu_all'])
    assert count>0
    def phase(k):return round(100*(b[k]-a[k])/dt)/100
    out={'scope':'Stock camera-test, camera-service, GUI and supervisor, same boot/same PIDs. Idle video AF-C, no clip. KiB. Not evidence for long recording or standby across boots.',
         'samples':len(rows),'first_sample_after_entry_s':rows[0]['from_enter_s'],
         'observation_duration_s':rows[-1]['seconds']-rows[0]['seconds'],
         'cpu_observation_s':dt,'raw_progress_per_s':phase('source'),'preview_progress_per_s':phase('preview'),
         'cpu_idle_pct':round(100*(b['cpu_all'][3]-a['cpu_all'][3])/count,2),
         'available':metrics([x['memory']['MemAvailable']for x in rows]),'processes':{}}
    for i,k in enumerate(p):
        a1=a['processes'][k];b1=b['processes'][k]
        assert all(x['processes'][k]['start']==a1['start'] for x in live)
        share=round(100*(b1['cpu_own']-a1['cpu_own'])/count,2)
        name=['video','control','ui','factory_tool'][i]
        out['processes'][name]={
            'cpu_pct_of_all_cores_excluding_children':share,
            **{field:metrics([x['processes'][k][field]for x in rows])for field in ['RssAnon','VmRSS','VmSwap','Threads']}}
    (HERE/'standby-observation.json').write_text(json.dumps(out,indent=2)+'\n')
    print(out['observation_duration_s'],out['raw_progress_per_s'],out['preview_progress_per_s'],out['cpu_idle_pct'],out['available'])
    print({key:x['RssAnon']['change']for key,x in out['processes'].items()})
if __name__=='__main__':run()
