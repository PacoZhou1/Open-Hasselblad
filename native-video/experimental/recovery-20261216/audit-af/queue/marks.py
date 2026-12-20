"""Read a stopped take's optional g50q.bin. Reject unrelated or incomplete data."""
import json
from pathlib import Path
import struct
import sys

HEAD=struct.Struct('<QQ8I')
SUB=struct.Struct('<QII')
HAR=struct.Struct('<Q6I')
DISK=struct.Struct('<QQII')


def read(path,identity,expected_frames):
    data=Path(path).read_bytes()
    magic,start,pid,clip,ring,frames,n,slow,d,threshold=HEAD.unpack_from(data)
    if magic!=0x3130513035473258 or (pid,clip,start)!=identity or frames!=expected_frames:
        raise ValueError('g50q: clip identity mismatch')
    if (ring not in [32<<20,48<<20,64<<20,80<<20] or n!=min(frames,4096)
            or threshold!=8000000 or d!=min(slow,1024)
            or len(data)!=HEAD.size+n*(SUB.size+HAR.size)+d*DISK.size):
        raise ValueError('g50q: truncated or invalid header')
    off=HEAD.size
    sub=list(SUB.iter_unpack(data[off:off+n*SUB.size]))
    off+=n*SUB.size
    harvest=list(HAR.iter_unpack(data[off:off+n*HAR.size]))
    disk=list(DISK.iter_unpack(data[off+n*HAR.size:]))
    if any(ts<start or got<ts or not size or size>ring or queued>ring or flags>7
           for (ts,idx,waits),(got,ring_us,copy_us,release_us,queued,size,flags)
           in zip(sub,harvest)):
        raise ValueError('g50q: invalid packet timing or size')
    if any(s<start or e-s<threshold or not size or size>q or q>ring for s,e,size,q in disk):
        raise ValueError('g50q: invalid writer record')
    return dict(ring=ring,frames=frames,slow=slow,sub=sub,harvest=harvest,disk=disk)


def analyze(folder):
    from history import load,pct
    import numpy as np
    h,m,ids,arr,end,ok,c=load(folder)
    key=(h['pid'],h['clip'],h['clip_begin_mono_ns'])
    q=read(folder/'g50q.bin',key,m['frames'])
    if not q['frames'] or h.get('coverage_partial') or m['lost']:
        raise ValueError('Need a complete short trace')
    sub=np.asarray(q['sub'],dtype='i8')
    got,room,copy,put,queued,size,flags=np.asarray(q['harvest'],dtype='i8').T
    pair,ordinal,tries=sub.T
    if not np.array_equal(np.flatnonzero(ok),ordinal):
        raise ValueError('Different submission order, or different clip')
    ca=c[ordinal]
    if (np.any(pair<ca[:,6]) or np.any(pair>ca[:,8]) or np.any(got<ca[:,7])
        or np.any(np.diff(got)<=0) or int(sum(size))!=m['bytes']):
        raise ValueError('Timing, bytes or clip identity mismatch')
    disk=np.asarray(q['disk'],dtype='i8').reshape(-1,4)
    room_end=got+1000*room
    copy_end=room_end+1000*copy
    release=copy_end+1000*put
    stalled=(flags&3)!=0
    pair_ms=(pair-ca[:,6])/1e6
    def overlap(i,j,a,b):
        return float(np.maximum(0,np.minimum(b,j)-np.maximum(a,i)).sum()/1e6)
    def attribution(i,j):
        restricted=overlap(i,j,got[stalled],room_end[stalled])
        return dict(ms=round((j-i)/1e6,3),
                    room_pressure_ms=round(restricted,3),
                    copying_ms=round(overlap(i,j,room_end,copy_end),3),
                    releasing_ms=round(overlap(i,j,copy_end,release),3),
                    slow_io_overlap_ms=round(overlap(i,j,disk[:,0],disk[:,1]),3))
    events=[]
    for i in np.flatnonzero(~ok):
        k=np.searchsorted(ca[:,6],arr[i])-1
        state='queued'
        if k>=0:
            state=('blocked_pair' if tries[k] else 'pair_path') if pair[k]>arr[i] else (
                'ics' if ca[k,8]>arr[i] else 'sync' if ca[k,9]>arr[i] else
                'hal' if ca[k,10]>arr[i] else 'submit_done')
        events.append(dict(frame=int(ids[i]),at_arrival=state,**attribution(arr[i],end[i])))
    pressure=[dict(frame=int(ids[ordinal[k]]),**attribution(ca[k,6],pair[k]))
              for k in np.flatnonzero((tries>0)&(pair_ms>=16))]
    return dict(source=folder.name,frames=len(pair),identity=key,ring_bytes=q['ring'],
        writes_over_8ms=q['slow'],recorded_writes=len(disk),slow_write_ms=pct((disk[:,1]-disk[:,0])/1e6),
        blocked_pairs=int(sum(tries>0)),pair_ms=pct(pair_ms[tries>0]),
        after_pair_to_sync_ms=pct((ca[:,8]-pair)/1e6),ring_pressure_frames=int(sum(stalled)),
        pressure_ms=pct(room[stalled]/1000),copy_ms=pct(copy/1000),release_ms=pct(put/1000),
        slot_timeouts=events,long_pair_stalls=pressure)


if __name__=='__main__':
    print(json.dumps([analyze(Path(arg)) for arg in sys.argv[1:]],indent=2))
