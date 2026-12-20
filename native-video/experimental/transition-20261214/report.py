"""Publish aggregate timing and state results only, without device media."""
from pathlib import Path
import re,json
HERE=Path(__file__).resolve().parent
B=HERE.parents[2]/'local-verification/remaining-20261214'
W=B/'trial-j'
T=B/'transition'
def load(p):return json.loads(p.read_text())
def details(tag, r):
    w=W/tag
    meta=load(w/'meta.json')
    if meta.get('raw_gap_before_id'):
        start=r.get('first_id')
        if start is not None:
            r['first_gap_seconds']=round((meta['raw_gap_before_id']+1-start)/meta['fps'],3)
        r['first_gap_ids']=[meta['raw_gap_before_id'], meta['raw_gap_after_id']]
    r['peak_queue_MiB']=round(meta['queue_max']/1048576,2)
    r['peak_write_ms']=meta['write_ms_max']
    raw=(w/'stats').read_text()
    match=re.search(r'seen=(\d+) active=(\d+) bypass=(\d+) missing=(\d+) video_iso=(\d+):(\d+)',raw)
    if match:
        r['nr']={k:int(v) for k,v in zip(('seen','filtered','bypass','unknown','isoMin','isoMax'),match.groups())}
    r['prewarmed']=bool(load(w/'pre').get('encoder_ready'))
    events=load(w/'gui-events.json')
    if tag.startswith(('sp','so','sn','sq')):
        req=re.findall(r'^(\d+\.\d+) cmd (\d{13}-\d+) start session=up ',(w/'sup').read_text(),re.M)[-1][1]
        at=int(req.split('-')[0])
        proof=next((e for e in events if e['e']=='first_raw_frame' and e['d']['request']==req),None)
        swap=next(e for e in events if e['e']=='first_red_swap' and e['t']>=at)
        state=next(e for e in events if e['e']=='rec_response' and e['d']['id']==req and e['d']['phase']=='recording')
        if proof:
            assert proof['d']['frames']>0 and proof['d']['seq']==load(w/'pre')['seq_ack']+1
            assert proof['t']<=swap['t'] and proof['d']['frames']<=meta['frames']
            r['first_native_count']=proof['d']['frames']
            r['response_ms']['positive_receipt']=proof['t']-at
        assert min(state['t'],proof['t'] if proof else state['t'])<=swap['t']
        r['response_ms'].update(red_swap=swap['t']-at,regular_state=state['t']-at)
    if (w/'priority.jsonl').is_file() and tag.startswith(('sn','so','sq')):
        from timeline import timeline
        r['timing']=timeline(tag)

def measure(name,clips=()):
    d=T/name
    if name=='before':
        ui=load(W/'evening/usbm-activity.json')
    else:
        ui=load(d/'gui.json')
    begin=[e for e in ui['events'] if e['e']=='mode_transition_begin' and e['d']['target']=='video'][-1]
    source=ui
    if ui['modeSwitchActive'] and (d/'after-gui.json').exists():
        source=load(d/'after-gui.json')
    end=next(e for e in source['events'] if e['e']=='mode_transition_ready' and e['t']>=begin['t'])
    assert end['d']['target']=='video' and end['d']['reason']=='fresh_video_frame'
    out=dict(ui_ms=end['d']['ms'],origin='body' if name=='before' else 'same UI mode action via test command')
    if name!='before':
        post=load(d/'post.json')
        a,b=post['a'],post['b']
        out['raw_advance']=b['raw_total']-a['raw_total']
        out['color_advance']=b['preview_seen']-a['preview_seen']
        out['source_valid']=out['raw_advance']>0 and out['color_advance']>0 and not b['error']
        out['keys']=bool(b['guard'] and ui['inputRoute']==3 and ui['bodyReady'] and ui['nativeShutter']
                     and 'Override(3)' in post['cam'] and 'SlowBurst(6)' in post['cam'])
        out['af_running']='RunningCont(3)' in post['cam']
        out['preview']=ui['stock']=='liveview' and ui['ispView'] and end['d']['target']=='video'
        out['rate']=int(post['state']['profile_id'].split('_')[-1])
    phase=(d/'session.txt').read_text()
    marks={label:float(t) for t,label in re.findall(r'^(\d+\.\d+)\s+([a-z0-9_]+)',phase,re.M)}
    out['known_stage_ms']={}
    for key,sta,fin in [('launch','owned_service','owned_ready'),('focus','owned_ready','af_intent_entry_cleared'),
                        ('graph','s9_still_finished','s9_graph_ready'),('preview','s9_probe','s9_ml_active'),
                        ('to_exit','restore_begin','restore_end')]:
        if sta in marks and fin in marks:
            out['known_stage_ms'][key]=round((marks[fin]-marks[sta])*1000)
    out['recordings']=[]
    for tag in clips:
        j=load(W/tag/'verdict.json')
        out['recordings'].append({k:j[k] for k in ('first_id','recorded','expected','missing','continuous','events','error','rate_measured') if k in j})
    if name[0] in 'hijklnopq':
        import sys
        sys.path.insert(0,str(HERE.parent/'record-response-20261214/latency'))
        from compare_active import read
        before=load(d/'before.json')
        mode='M' if 'Manual(0)' in before['camera'] else 'A'
        assert ('Manual(0)' if mode=='M' else 'AperturePriority(1)') in before['camera']
        assert before['state']['mode']=='photo' and before['state']['photo_ready']
        expected='usbn' if name=='player30' else 'usbp' if name.startswith('p') else 'turn'+name[0]
        assert '/'+expected+'/supervisor.sh' in before['version']
        out['trial']=expected
        out['exposure']=mode
        out['stock_live_at_request']='LiveViewState_Active(1)' in before['camera']
        out['entry_guard']='action=init_property5_admitted' in (d/'service-events.txt').read_text() if (d/'service-events.txt').exists() else None
        site=T/(name+'-site-counts.json')
        dpc=load(site)[0] if site.is_file() else ''
        if (d/'apply.log').exists():dpc+='\n'+(d/'apply.log').read_text()
        if dpc: assert 'base=5091 additions=42 effective=5133' in dpc
        found=re.search(r'frame=(\d+) rc=0 mapped=(\d+) repaired=(\d+)',dpc)
        if found:
            frame,mapped,repaired=map(int,found.groups())
            assert mapped==5133
            out['dpc_sample']={'mapped':mapped,'repaired':repaired,'at_start':frame==j.get('first_id')}
        assert out['source_valid'] and out['keys'] and out['af_running'] and out['preview']
        for tag,r in zip(clips,out['recordings']):
            r['clock']='per-frame' if (W/tag/'frames.jsonl').is_file() else 'source aggregate'
            timings=read(W/tag)
            r['response_ms']={k:v for k,v in timings.items() if k in ('to_post','to_positive_count','to_ui','stop_to_ui')}
            r['first_text']=timings['first_text'].strip()
            details(tag,r)
            during=(W/tag/'during').read_text()
            assert ('Manual(0)' if mode=='M' else 'AperturePriority(1)') in during
    return out

def compile_report(matrix):
    results={n:measure(n,clips) for n,clips in matrix.items()}
    (HERE/'measurements.json').write_text(json.dumps(results,indent=2)+'\n')
    print([(n,r['ui_ms']) for n,r in results.items()])
    return results

if __name__=='__main__':
    compile_report({'before':['m30owner'],'a30':['sa30'],'b30':['sb30','sb30warm'],'c30':['sc30'],'d30':['sd30'],
                    'd30r':[],'d25':['sd25'],'d24':['sd24'],'e25':['se25'],'e24':['se24'],'e25r':[],
                    'f25':['sf25'],'f25repeat':[],'g25':['sg25'],
                    **{t:['s'+t] for t in ('h24','h25','h30','h24m','h25m','h30m','h30long')},
                    'i30':['si30'],'player30':[], 'j30e':['sj30e','sj30ewarm'],
                    'k30':['sk30','sk30w'],'l30':['sl30','sl30w'],
                    'p24':['sp24'],'p25':['sp25'],'p30':['sp30','sp30w'],
                    'n24':['sn24'],'n25':['sn25'],'o24':['so24'],'o25':['so25'],
                    'q24':['sq24'],'q24r':['sq24r'],'q25':['sq25'],'q30':['sq30']})
