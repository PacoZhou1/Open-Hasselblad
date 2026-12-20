"""Command→UI uses wall time only; handoffs use uptime, sensor uses monotonic."""
import re, json, sys
from candidate_latency import WORK
W=WORK/'trial-j'

def read(d):
    events=json.loads((d/'gui-events.json').read_text())
    sup=(d/'sup').read_text()
    trace=(d/'session-trace').read_text()
    info=json.loads((d/'verdict.json').read_text())
    def command(action):
        match=re.findall(r'^(\d+\.\d+) cmd (\d{19}|\d{13}-\d+) '+action+r' session=up ',sup,re.M)
        start,key=match[-1]
        stamp=int(key.split('-')[0]) if '-' in key else int(key)//1000000
        return float(start),key,stamp
    a,key,request=command('start')
    b,_,end=command('stop')
    assert a<b and request<end
    def stamp(log,what):
        time=float(re.findall(r'^(\d+\.\d+) '+what+r'(?: |$)',log,re.M)[-1])
        assert time>=a, (d,what,time)
        return time
    def elapsed(x,y):return round((x-y)*1000)
    first=next(v for v in events if v['e']=='rec_response' and v['d']['phase']=='recording' and v['d']['id']==key)
    badge=next(v for v in events if v['e']=='badge' and request<=v['t']<end and v['d']['text'].startswith('REC'))
    saved=next(v for v in events if v['e']=='phase' and v['d']['phase']=='saved' and v['t']>=end)
    assert badge['d']['text'].endswith('00:00') and first['d']['frames']>0
    launch=stamp(sup,'job_start rec')
    guard=stamp(trace,'record_guard_begin')
    posted=stamp(trace,'record_command')
    ack=stamp(trace,'record_ack')
    stop=stamp(trace,'stop_command')
    phase=stamp(sup,'first_visible_commit')
    finish=stamp(sup,'job_end stop rc=0')
    result=dict(rate=info['fps'],frames=info['recorded'],missing=info['missing'],continuous=info['continuous'],
                to_worker=elapsed(launch,a),to_guard=elapsed(guard,a),guard_to_post=elapsed(posted,guard),
                post_to_ack=elapsed(ack,posted),to_post=elapsed(posted,a),to_positive_count=elapsed(phase,a),
                to_ui=badge['t']-request,first_count=first['d']['frames'],first_text=badge['d']['text'],
                stop_to_post=elapsed(stop,b),stop_to_publish=elapsed(finish,b),stop_to_ui=saved['t']-end)
    if '-' in key:
        presses=[v for v in events if v['e']=='shutter' and v['d']['accepted'] and v['t']<=end+100]
        if len(presses)>=2:
            first_press,last_press=presses[-2:]
            if abs(request-first_press['t'])<3500 and abs(end-last_press['t'])<3500:
                result.update(press_to_ui=badge['t']-first_press['t'],
                              press_to_saved=saved['t']-last_press['t'])
    if (d/'frames.jsonl').is_file():
        with (d/'frames.jsonl').open() as fp:
            header=json.loads(next(fp));f=json.loads(next(fp))
        assert f['callback_index']==0
        result.update(enable_to_first=round((f['arrival_mono_ns']-header['recording_enable_before_ns'])/1e6,2))
    return result

if __name__=='__main__':
    samples={k:read(W/k) for k in sys.argv[1:]}
    print(json.dumps(samples,ensure_ascii=False,indent=2))
