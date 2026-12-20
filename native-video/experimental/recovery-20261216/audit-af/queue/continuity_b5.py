"""Offline decomposed 50p MOV/native-ID audit; only stored files, no camera."""
import hashlib
import json
import re
import struct
import sys
import tarfile
import numpy as np
from history import D, peak_candidates
from probe import EXP
sys.path.insert(0,str(EXP/'next-20261215'))
from continuity import movie, extend_ids

BASE=D/'device'
VER='20261216b5'
LIB=D/'receivers/50-aligned'


def ms(ns):
    return round(float(ns)*1.e-6,4)


def version():
    release=D/VER/'release'
    meta=json.loads((release/'manifest.json').read_text())
    name='/system/lib64/libx2v_quality50_'+VER+'.so'
    pin=json.loads((LIB/'receipt.json').read_text())
    with tarfile.open(release/meta['package']) as pack:
        data=pack.extractfile('payload'+name).read()
    assert data==(LIB/'g50.so').read_bytes()
    assert hashlib.sha256(data).hexdigest()==pin['binary']==meta['runtime'][name]
    assert hashlib.sha256((LIB/'resident.c').read_bytes()).hexdigest()==pin['source']
    return dict(binary=pin['binary'],source=pin['source'],raster=pin['geometry'],input_slots=pin['input_slots'])


def trace(d):
    h,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    assert h['fps']==50 and h['used']==h['committed']==len(rows)
    assert all(v['commit']==1 and v['callback_index']==k for k,v in enumerate(rows))
    v=lambda col:np.array([x[col] for x in rows],dtype='i8')
    ids=v('native_id')
    ok=v('prepare_rc')==0
    arrival=v('arrival_mono_ns')
    end=v('own_end_mono_ns')
    assert np.all(np.diff(ids)>0) and np.all(arrival[1:]>=end[:-1])
    assert not np.any(v('flags')&2)
    idle=arrival[1:]-end[:-1]
    k=int(idle.argmax())
    summary=dict(prefix=len(ids),missing_before_receive_prefix=int(np.diff(ids).sum()-len(ids)+1),
        rejected_prefix=int((~ok).sum()),max_inter_callback_ms=ms(idle[k]),
        after_id=int(ids[k]),over40ms=int((idle>40000000).sum()))
    return summary,h,ids,v('source_us'),arrival,end,ok,idle

def audit(d):
    info,h,idx,ts,t,e,ok,idle=trace(d)
    ids,us=idx.tolist(),ts.tolist()
    if h['overflow']:
        extend_ids(d/'g50-ids.bin',h,ids,us)
    m=json.loads((d/'meta.json').read_text())
    receipt=json.loads((d/'saved').read_text())
    n=m['frames']
    assert n==h['reserved']==len(ids)==len(us)==m['seen']
    assert all(receipt[key]==n for key in ('seen','copied','submitted','harvested','written'))
    assert all(not m[key] and not receipt[key] for key in ('error','lost','dropped'))
    assert not m['slot_wait_timeout'] and ok.all() and not receipt['copy_errors']
    quality=(d/'quality').read_text()
    line,=re.findall(r'clock samples=(\d+) first=(\d+) last=(\d+) breaks=(\d+) reversals=(\d+) span=(\d+) longest=(\d+)',quality)
    did,dus=np.diff(ids),np.diff(us)
    holes=np.flatnonzero(did>1)
    assert np.all(did>0) and np.all(abs(dus-20000*did)<500)
    assert tuple(map(int,line))==(n,ids[0],ids[-1],len(holes),0,us[-1]-us[0],int(max(dus)))
    assert us[-1]-us[0]==m['source_span_raw']==receipt['source_span_raw']
    nr,=re.findall(r'policy=g50_no_nr_dpc seen=(\d+) active=0 bypass=(\d+) missing=0 video_iso=(\d+):(\d+) repaired=(\d+)',quality)
    assert n==int(nr[0])==int(nr[1]) and int(nr[-1])>0
    tail=(d/'tail').read_bytes()
    movie(tail,int((d/'size').read_text()),n,50,m['bytes'])
    assert struct.unpack_from('>IIII',tail,tail.rindex(b'stts')+4)==(0,1,n,1000)
    c=np.fromfile(d/'g50.bin','<i8').reshape(-1,14)
    assert len(idx)==len(c)
    assert np.all(np.diff(c[:,[0,5,6,8,9,10,7]],axis=1)>=0)
    assert np.all(np.diff(c[:,[0,5,6,8,9,10,7]],axis=0)>0)
    assert np.all(t<=c[:,0]) and np.all(c[:,5]<=e)
    unsent=np.searchsorted(c[:,5],t)-np.searchsorted(c[:,9],t)
    peaks=peak_candidates(d,m,np.asarray(ids),np.ones(n,dtype=bool))
    assert peaks and max(unsent)<=5
    i=int(idle.argmax())
    gap=[]
    for k0 in holes:
        k=int(k0)
        item=dict(before=ids[k],after=ids[k+1],missing=ids[k+1]-ids[k]-1,
            source_ms=[(us[z]-us[0])/1000 for z in (k,k+1)],movie_ms=[20*k,20*k+20],
            source_step_ms=(us[k+1]-us[k])/1000,movie_step_ms=20)
        if k<len(idle):
            item.update(callback_step_ms=ms(t[k+1]-t[k]),external_ms=ms(idle[k]),
                        callbacks_since_largest_idle=k-i)
        gap.append(item)
    span=us[-1]-us[0]
    nearby=[]
    for j in range(max(0,i-2),min(len(c),i+9)):
        nearby.append(dict(native_id=int(idx[j]),callback=j,
            source_step_ms=0 if not j else (us[j]-us[j-1])/1000,
            arrival_ms=ms(t[j]-e[i]),end_ms=ms(e[j]-e[i]),
            start_to_slot_ms=ms(c[j,0]-t[j]),not_submitted_lower_bound=int(unsent[j]),
            submit_ms=ms(c[j,7]-c[j,6]),submit_end_ms=ms(c[j,7]-e[i])))
    full=np.flatnonzero(unsent==5)
    return dict(**info,pid=h['pid'],clip=h['clip'],native_ids=n,first_id=ids[0],last_id=ids[-1],
        saved=n,missing_before_callback=sum(x['missing'] for x in gap),gaps=gap,
        native_span_us=span,nominal_span_us=(n-1)*20000,span_delta_us=span-(n-1)*20000,
        movie_duration_ms=20*n,source_to_output_ratio=round(span/((n-1)*20000),7),
        arrival_cadence_from_source=round((n-1)*1e6/span,6),video_iso=nr[2:4],repairs=int(nr[-1]),
        ring_max=m['queue_max'],write_max_ms=m['write_ms_max'],ring_peak_possible=peaks,
        wait_recovered=m['slot_wait_recovered'],full_unsent_ids=idx[full].tolist(),
        external_ms_pct=np.percentile(idle/1e6,[50,95,99,99.9,100]).round(4).tolist(),
        selected_start_ms=ms(t[i]-t[0]),next_callback_after_submit_ms=ms(t[i+1]-c[i,7]),
        largest_callback_interval_ms=ms(t[i+1]-t[i]),near_largest_idle=nearby)


def run():
    key=version()
    controls={str(f.parent.relative_to(BASE)):trace(f.parent)[0] for f in sorted(BASE.glob('20261216[ab]?/*/g50.bin'))}
    clips={name:audit(BASE/VER/('50-b5-'+name)) for name in ('long','silent','normal')}
    return dict(scope='Existing local traces only. Native/source IDs and MOV sample timing through full B5 clips. '
                'Detailed wall timing on <=4096 callbacks per take, time zero at own_end before largest external interval. '
                'Clock order verified; wall delay does not identify thread, I/O, out-of-scope code or vendor cause.',
                pin=key,controls=controls,b5=clips)


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
