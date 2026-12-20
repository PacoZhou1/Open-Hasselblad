"""Compare matching events on the device uptime clock; UI durations stay separate."""
from pathlib import Path
import json,statistics
from decimal import Decimal
HERE=Path(__file__).resolve().parent
T=HERE.parents[2]/'local-verification/remaining-20261214/transition'
steps=['dispatch','precheck','stop_photo','load_service','focus_and_stop_still',
       'drive_and_keys','start_graph','wait_preview','final_route','publish']
def trace(s,marker):
    return [int(Decimal(line.split()[0])*1000) for line in s.splitlines()
            if line.partition(' ')[-1].startswith(marker) and line.split()[0][0].isdigit()]
def compare(case,data):
    d=T/case
    sup=(d/'supervisor.txt').read_text()
    ses=(d/'session.txt').read_text()
    old=case=='player30'
    jobs=[s for s in sup.splitlines() if ' cmd ' in s and ' video_on session=down' in s]
    command=int(Decimal(jobs[-1].split()[0])*1000)
    start=trace(sup,'job_start enter ')[-1];end=trace(sup,'job_end enter rc=0')[-1]
    def event(x):
        ts,=[t for t in trace(ses,x) if start<=t<=end]
        return ts
    ts=[command,start,event('enter gui_mode='),event('stock_stopped'),event('owned_ready'),
        event('drive_prepare'),event('video_keys_guard_armed'),event('op_ok setup_dcam_stream_group 13'),
        event('isp_preview_ml_started' if old else 's9_ml_active'),event('enter_ok'),end]
    assert ts==sorted(ts) and data['source_valid'] and data['keys'] and data['af_running']
    assert len(steps)+1==len(ts)
    vals=dict(zip(steps,[b-a for a,b in zip(ts,ts[1:])]))
    assert sum(vals.values())==end-command
    return dict(ui_ms=data['ui_ms'],command_to_job_end_ms=end-command,stages_ms=vals)
def run():
    data=json.loads((HERE/'measurements.json').read_text())
    cases=['player30','q30','q25','q24','q24r']
    r={c:compare(c,data[c]) for c in cases}
    a,b=(r[c]['stages_ms'] for c in cases[:2])
    out=dict(observations=r,delta_30p_ms={k:a[k]-b[k] for k in steps},
             q_median_ms={k:statistics.median(r[c]['stages_ms'][k] for c in cases[1:]) for k in steps})
    print(out['delta_30p_ms'],out['q_median_ms'])
    (HERE/'entry-stages.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
