"""Use MOV sample tables and camera records, never frame count alone."""
import json, re, sys
from pathlib import Path
from statistics import median
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'af-drive-20261214'))
from verify_controls import parse,clip,check
R=ROOT/'local-verification/record-response-20261214'
B=ROOT/'local-verification/remaining-20261214'
def read(f):return json.loads(f.read_text())
def interval(d):
    meta=read(d/'meta.json')
    mov=parse(d)
    assert meta['fourcc']=='aprn' and meta['fps']==mov['fps'] and meta['frames']==mov['frames']
    result=dict(recorded=mov['frames'],fps=mov['fps'],duration=round(mov['duration'],4),
        callback=meta['seen'],declared_drops=meta['dropped'],lost=meta['lost'],
        wait_count=meta.get('slot_wait_count'),timeouts=meta.get('slot_wait_timeout'),
        longest_wait_us=meta.get('slot_wait_max_us'),write_peak_ms=meta.get('write_ms_max'),
        submit_peak_ms=meta.get('sub_ms_max'),error=meta['error'])
    if (d/'frames.jsonl').exists():
        head,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
        assert head['committed']==head['reserved']==len(rows)==meta['seen']
        assert not head['coverage_partial'] and not head['overflow']
        assert all(x['callback_index']==i and x['commit']==1 for i,x in enumerate(rows))
        first=rows[0]
        assert rows[-1]['source_us']-first['source_us']==meta['source_span_raw']
        expected=round(meta['source_span_raw']*meta['fps']/1.e6)+1
        events=[]
        for a,b in zip(rows,rows[1:]):
            delta=(b['native_id']-a['native_id'])&0xffffffff
            us=b['source_us']-a['source_us']
            assert 0<delta<2000 and 0<us
            if delta!=1 or abs(us*meta['fps']/1e6-1)>.4:
                events.append(dict(kind='source',index=b['callback_index'],n=delta-1,
                    at_s=round((b['source_us']-first['source_us'])/1e6,4),gap_us=us))
        for f in rows:
            if f['prepare_rc']:
                events.append(dict(kind='prepare',index=f['callback_index'],code=f['prepare_rc'],
                   at_s=round((f['source_us']-first['source_us'])/1e6,4),elapsed_us=f['prepare_elapsed_us']))
        events.sort(key=lambda x:x['index'])
        result.update(expected=expected,missing=expected-mov['frames'],events=events,
            prepare_median_us=median(f['prepare_elapsed_us'] for f in rows),
            first_id=first['native_id'],last_id=rows[-1]['native_id'],
            arrival_s=first['arrival_mono_ns']/1e9,stop_s=head['recording_disable_after_ns']/1e9)
        result['continuous']=(not events and expected==meta['frames']==meta['seen'] and
            all(meta.get(k,0)==0 for k in ('error','lost','dropped','gain_missing_frames','slot_wait_timeout')))
        if result['continuous'] and meta['fps'] in (24,25,30):
            result['rate_measured']=clip(d)['actual']
    else:
        data=(d/'stats').read_text()
        m=re.search(r'X2V_QUALITY clock samples=(\d+) first=(\d+) last=(\d+) breaks=(\d+) reversals=(\d+) span=(\d+) longest=(\d+)',data)
        if not m: raise ValueError('missing native clock data: '+str(d))
        n,first,last,gaps,rev,span,longest=map(int,m.groups())
        assert span==meta['source_span_raw'] and n==meta['seen']
        expected=round(span*meta['fps']/1e6)+1
        ok=(n==expected==meta['frames']==last-first+1 and not gaps and not rev
             and longest*meta['fps']<1400000 and all(meta.get(k,0)==0 for k in
             ('error','lost','dropped','gain_missing_frames')))
        result.update(expected=expected,missing=expected-meta['frames'],continuous=ok,
            first_id=first,last_id=last,source_breaks=gaps,max_interval_us=longest,
            rate_measured=round((n-1)*1.e6/span,4),clock_kind='in-camera aggregate, not per-frame trace')
    return result

def physical():
    stamp,boot=(R/'clock-user.txt').read_text().splitlines()
    assert boot==read(R/'boot-14h.json')['now'].splitlines()[-1]
    assert boot!=(ROOT/'local-verification/af-drive-20261214/acceptance/20261214h-results/boot-before').read_text().strip()
    lo,wall,hi=map(float,stamp.split())
    assert 0<=hi-lo<.1
    offset=wall-(lo+hi)*500
    ui=[json.loads(x.split('X2V_PRR_GUI ')[1]) for x in (R/'phys.txt').read_text().splitlines() if 'X2V_PRR_GUI ' in x and x.endswith('}')]
    shutter=[e['timestampMs'] for e in ui if e['event']=='shutter' and e['detail'].get('accepted') and e['detail'].get('source')=='forwarded']
    start,stop=shutter
    commands=[x for x in ui if x['event']=='command' and x['name'] in ['start','stop']]
    assert len(commands)==2
    sup=(R/'phys-sup.txt').read_text()
    for cmd,ms in zip(commands,shutter):
        match=re.search(r'(\d+\.\d+) cmd '+re.escape(cmd['id'])+' '+cmd['name']+r'\b',sup)
        assert match and -.05<(float(match[1])*1000+offset-ms)*.001<.8
    badges=[x for x in ui if x['event']=='badge']
    rec=next(x for x in badges if x['detail']['text'].startswith('REC'))
    assert rec['detail']['text'].split()[-1]=='00:00'
    saved=next(x for x in badges if x['detail']['text']=='已保存')
    first=next(x for x in ui if x['event']=='rec_response' and x['detail']['phase']=='recording')
    assert first['detail']['id']==commands[0]['id'] and first['detail']['frames']>0
    assert any(x['event']=='vot_tracking_hint' and x['detail']['reason']=='detection' for x in ui)
    sample=interval(R/'14i-user7')
    assert sample['continuous']
    return dict(clock_sample_ms=round((hi-lo)*1000),first_source_after_accept_ms=round(sample['arrival_s']*1000+offset-start),
        accepted_to_rec_ms=rec['timestampMs']-start,first_display='00:00',
        first_receipt_written=first['detail']['frames'],physical_interval_ms=stop-start,
        stop_accepted_to_recorder_off_ms=round(sample['stop_s']*1000+offset-stop),
        stop_accepted_to_saved_ms=saved['timestampMs']-stop,
        caveat='Wall/uptime alignment estimates callback arrival, not shutter contact or exposure time.')

def report():
    out={'physical':physical(),'cases':{}}
    for name in ['14h1','14h2','14i1','14i2','14i-user7']:
        case=interval(R/name)
        if (R/(name+'.log')).exists():
            data=(R/(name+'.log')).read_text()
            start=float(re.search(r'(\d+\.\d+) post start',data)[1])
            stop=float(re.search(r'(\d+\.\d+) post stop',data)[1])
            first=re.search(r'(\d+\.\d+) ui recording:[^ ]* frames=(\d+)',data)
            case['from_mailbox_ms']=dict(
                first_callback=round((case['arrival_s']-start)*1000),
                sampled_recording_state=round((float(first[1])-start)*1000) if first else None,
                stop_to_off=round((case['stop_s']-stop)*1000))
        out['cases'][name]=case
    for d in sorted(B.iterdir()):
        if d.is_dir() and (d/'meta.json').exists() and (d/'tail').exists():
            entry=interval(d)
            if (d/'stats').exists():
                entry['filter']=(d/'stats').read_text().splitlines()
            out['cases'][d.name]=entry
    return out

if __name__=='__main__':
    result=report()
    (B/'evidence.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['physical'])
    for k,v in result['cases'].items():
        print(k,v['recorded'],'/',v.get('expected','?'),v.get('continuous'),v['timeouts'])
