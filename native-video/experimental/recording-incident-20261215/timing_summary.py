from pathlib import Path
import json,sys,tarfile,hashlib
HERE=Path(__file__).resolve().parent
J=HERE.parents[2]/'local-verification/recording-incident-20261215'
def read(f):return json.loads(f.read_text())
def series(d):
    rows=read(d/'screen.json')['events']
    starts=[r for r in rows if r['e']=='rec_response' and r['d']['phase']=='starting']
    assert starts
    id=starts[-1]['d']['id']
    start=int(id.split('-')[0])
    e=[r for r in rows if r['t']>=start]
    red=[r['t']-start for r in e if r['e']=='first_red_swap']
    fs=[r['t']-start for r in e if r['e']=='fresh' and not r['d']['fresh']]
    badges=[(r['t']-start,r['d']['text']) for r in e if r['e']=='badge']
    secs=[int(t[-2:])+60*int(t[-5:-3]) for _,t in badges if t.startswith('REC')]
    return dict(red_swap_ms=red,one_red_update=len(red)==1,stale_at_ms=fs,recording_labels=secs,monotone=bool(secs) and secs==sorted(secs),
            full_seconds=bool(secs) and secs==list(range(secs[-1]+1)),status_lost=any('失联' in t for _,t in badges))
def route_times(d):
    rows=[]
    e=(d/'qa-events').read_text().splitlines()
    for fps in [24,25,30]:
        i=next(j for j,q in enumerate(e) if q.endswith(' up '+str(fps)))
        ev=[float(k.split()[0]) for k in e[i-1:i+7]]
        assert e[i-1].endswith(' video_on') and e[i+1].endswith(' start') and e[i+3].endswith(' stop')
        f=d/str(fps)
        h,*r=map(json.loads,(f/'frames.jsonl').read_text().splitlines())
        m=read(f/'meta.json')
        # match one command in a new idle session; never subtract absolute
        # monotonic stamps from the uptime (includes deep sleep).
        lines=(f/'session').read_text().splitlines()
        def stamp(key):
            vals=[z.split() for z in lines if ' '+key in z and z.split()[1]==key]
            assert len(vals)==1,(d,fps,key)
            return float(vals[0][0])
        gate,passed,cmd,ack=map(stamp,('record_guard_begin','record_guard_pass','record_command','record_ack'))
        assert gate<=passed<=cmd<=ack
        delay=(r[0]['arrival_mono_ns']-h['recording_enable_before_ns'])/1e6
        assert r[0]['commit'] and r[0]['callback_index']==0 and not r[0]['prepare_rc'] and delay>=0
        # The command is sent strictly after guard_pass, recording is enabled
        # before its seq_ack. Allow a 10ms uptime tick on each bracket edge.
        low=max(0,round(1000*(passed-ev[2])-10+delay,2))
        high=round(1000*(ack-ev[2])+10+delay,2)
        span=1+r[-1]['native_id']-r[0]['native_id']
        rows.append(dict(rate=fps,entry_to_ready=round(ev[1]-ev[0],3),software_command_to_ack=round(ack-ev[2],3),
                         to_full_confirmation=round(ev[3]-ev[2],3),stop_to_saved=round(ev[5]-ev[4],3),
                         guard_ms=round((passed-gate)*1000),
                         post_to_first_callback_bracket_ms=[low,high],
                         enable_to_first_callback_ms=round((r[0]['arrival_mono_ns']-h['recording_enable_before_ns'])/1e6,3),
                         first_callback_owned_ms=round((r[0]['own_end_mono_ns']-r[0]['arrival_mono_ns'])/1e6,3),
                         actual=m['frames'],expected=span,source_gaps=span-len(r),dropped=m['dropped'],lost=m['lost'],
                         first_prepare_ms=round(r[0]['prepare_elapsed_us']/1000,3),
                         row_prepare_mean_ms=round(sum(a['prepare_elapsed_us'] for a in r)/len(r)/1000,3),
                         above_budget=sum(a['prepare_elapsed_us']>1e6/fps for a in r),
                         write_peak_ms=m['write_ms_max']))
    return rows
def main():
    result=dict(scope='independent runs, no exposure/content matching; startup timing is software command to receiver ack, not time to screen',
        rates={},ui={})
    for x in ['t','v','w','x','y','z']:
        d=J/x/'acceptance'
        if (d/'30/meta.json').is_file():
            result['rates'][x]=route_times(d)
    for x in ('u/u-compare','u/u-sched','u/u-stat2','v/v-steady','x/x-plain','x/x-human','x/body','x/cold','y/body','y/cold','z/body','z/cold'):
        if (J/x/'screen.json').is_file():result['ui'][x]=series(J/x)
    (HERE/'timing-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print({x:[str(t['actual'])+'/'+str(t['expected']) for t in a]for x,a in result['rates'].items()})
if __name__=='__main__':main()
