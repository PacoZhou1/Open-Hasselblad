"""Timestamp bounds only: no camera, no counterfactual performance claim."""
import json
import struct
import numpy as np
from probe import L

D=L/'recovery-20261216'


def pct(x):
    return np.percentile(x,[50,95,99,100]).round(3).tolist() if len(x) else []


def peak_candidates(folder,m,ids,ok):
    # At publication qmax = MOV sample end - completed aligned bytes.
    # The writer ends either at an aligned sample boundary, or (from A7)
    # at the preceding boundary plus k full 8 MiB bursts. This is a necessary
    # congruence only: multiple hits do not establish timing or causality.
    tail=(folder/'tail').read_bytes()
    n=m['frames']
    def table(typecode,offset,fmt):
        p=tail.rindex(typecode)+offset
        assert struct.unpack_from('>I',tail,p-4)[0]==n
        return np.frombuffer(tail,dtype=fmt,count=n,offset=p).astype('i8')
    sizes=table(b'stsz',16,'>u4')
    offsets=table(b'co64',12,'>u8')
    assert offsets[0]==36 and sizes.sum()==m['bytes'] and np.all(np.diff(offsets)==sizes[:-1])
    ends=offsets+sizes
    possible=ends-m['queue_max']
    hits=[]
    for i in np.flatnonzero((possible>=0)&(possible%4096==0)):
        prior=np.r_[0,ends[:i]&-4096]
        distance=possible[i]-prior
        valid=distance==0
        if folder.parent.name>='20261216a7':
            valid|=(distance>0)&(distance%(8<<20)==0)
        if not np.any(valid):
            continue
        j=np.flatnonzero(valid)[-1]
        hits.append(dict(ordinal=int(i),native=int(ids[ok][i]),end=int(ends[i]),
            aligned_out=int(possible[i]),min_extra_full_bursts=int(distance[j]//(8<<20))))
    return hits


def load(folder):
    meta=json.loads((folder/'meta.json').read_text())
    head,*raw=map(json.loads,(folder/'frames.jsonl').read_text().splitlines())
    f=lambda k:np.array([r[k] for r in raw],dtype=np.int64)
    ids=f('native_id')
    arrival=f('arrival_mono_ns')
    end=f('own_end_mono_ns')
    accepted=f('prepare_rc')==0
    clocks=np.fromfile(folder/'g50.bin','<i8').reshape(-1,14)
    assert len(ids)==len(clocks)==head['committed']==head['reserved']==meta['seen']
    assert np.all((f('flags')&2)==0) and np.all(np.diff(ids)>0)
    assert sum(~accepted)==meta['slot_wait_timeout'] and sum(accepted)==meta['frames']
    assert not np.any(clocks[~accepted,:11])
    assert np.all(np.diff(clocks[accepted][:,[0,5,6,8,9,10,7]],axis=1)>=0)
    assert np.all(np.diff(clocks[accepted][:,[5,6,8,9,10,7]],axis=0)>0)
    return head,meta,ids,arrival,end,accepted,clocks


def audit(folder):
    head,m,ids,t,end,ok,clock=load(folder)
    version=folder.parent.name[8:]
    n=4 if version=='a3' else 5
    c=clock[ok]
    idx=ids[ok]
    # t5 = finished mapping and image work, t9 = about to call encode.
    # This is a lower bound on occupied inputs: earlier, submitted frames
    # keep their inputs until a distinct frame-empty callback.
    unsent=lambda times:np.searchsorted(c[:,5],times)-np.searchsorted(c[:,9],times)
    waiting=unsent(t)
    pair_phase=(c[:,8]-c[:,6])/1e6
    assert max(waiting)<=n
    full=np.flatnonzero(waiting==n)
    deadlines=[]
    for i in np.flatnonzero(~ok):
        j=np.searchsorted(c[:,5],t[i])-n
        state=lambda tm: ('queued' if tm<c[j,6] else 'before_sync' if tm<c[j,8] else
                          'sync' if tm<c[j,9] else 'encoder' if tm<c[j,10] else 'returned')
        assert waiting[i]==n and j>=0
        active=np.flatnonzero((c[:,6]<=end[i])&(end[i]<c[:,7]))
        assert len(active)<=1
        stage='none'
        if len(active):
            k=active[0]
            stage=('before_sync' if end[i]<c[k,8] else 'sync' if end[i]<c[k,9] else
                   'encoder' if end[i]<c[k,10] else 'after')
        deadlines.append(dict(frame=int(ids[i]),oldest=int(idx[j]),inputs=n,at_arrival=state(t[i]),
            at_deadline=stage,still_unsent=int(unsent(end[i])),elapsed_ms=round(float((end[i]-t[i])/1e6),3),
            oldest_submission_after_arrival_ms=round(float((c[j,9]-t[i])/1e6),3),
            pre_sync_phase_ms=round(float(pair_phase[j]),3),
            upstream_lag_ms=round(float((t[i]-t[0])/1e6-20*(ids[i]-ids[0])),3)))
    ready=full[ok[full]]
    k=np.searchsorted(c[:,5],t[ready])-n
    recovered=(c[k,9]-t[ready])/1e6
    lost=(ids[-1]-ids[0]+1)-len(ids)
    return dict(callbacks=len(ids),written=m['frames'],source_gaps=int(lost),timeouts=deadlines,
        peak_candidates=peak_candidates(folder,m,ids,ok),max_not_submitted=int(max(waiting)),
        slot_wait_count=m['slot_wait_count'],all_unsent_arrivals=len(full),
        all_unsent_successes=len(ready),successful_oldest_submit_ms=pct(recovered),
        max_queue_mib=round(m['queue_max']/1048576,3),max_write_ms=m['write_ms_max'],
        mean_mib_s=round(m['bytes']/1048576/(m['source_span_raw']/1e6+.02),2),
        pre_sync_ms=pct(pair_phase),encoder_call_ms=pct((c[:,10]-c[:,9])/1e6))


def summary():
    source=json.loads((D/'pressure.json').read_text())['takes']
    takes={key:audit(D/'device'/('20261216'+key.split('/')[0])/key.split('/')[1]) for key in source}
    events=[e for v in takes.values() for e in v['timeouts']]
    assert all(e['at_arrival']=='before_sync' for e in events)
    limits=[16,20,24,32,40,48,60,64]
    return dict(takes=takes,summary=dict(
        slots_full_not_submitted=sum(v['all_unsent_arrivals'] for v in takes.values()),
        same_state_recovered=sum(v['all_unsent_successes'] for v in takes.values()),
        missing_upstream=sum(v['source_gaps'] for v in takes.values()),
        at_entry_before_sync=len(events),
        at_deadline_before_sync=sum(e['at_deadline']=='before_sync' for e in events),
        at_deadline_encoder=sum(e['at_deadline']=='encoder' for e in events),
        still_full_unsubmitted=sum(e['still_unsent']==e['inputs'] for e in events),
        earliest_submission_after_arrival_ms=pct([e['oldest_submission_after_arrival_ms'] for e in events]),
        no_submit_before_given_ms={m:sum(e['oldest_submission_after_arrival_ms']>m for e in events)
                                    for m in limits}),
        controls={s:audit(D/'device/20261216b1'/s) for s in ('50-b1-default','50-b1-human','50-b1-sv132',
            '50-b1-high','50-b1-endurance','50-b1-A108')})


if __name__=='__main__':
    print(json.dumps(summary(),indent=2))
