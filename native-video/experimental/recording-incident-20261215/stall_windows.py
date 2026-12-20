"""Replay SSD stalls from MOV packet sizes, not hypothetical raw-frame sizes.
This is an upper envelope with no retirement while an I/O is blocked. It
does not predict drops: upstream encoder slots add a separate small buffer.
"""
import sys, json, itertools, struct
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'full50-20261214'))
from atoms import parse
B=HERE.parents[2]/'local-verification/recording-incident-20261215'
CAPS=(32,48,64,72,80,96,112)
def extract(d):
    meta=json.loads((d/'meta.json').read_text())
    mov=parse(d)
    data=(d/'tail').read_bytes()
    off=data.index(b'stsz',data.rindex(b'moov'))+8
    size,n=struct.unpack_from('>II',data,off)
    assert size==0 and n==mov['frames']==meta['frames']
    sizes=struct.unpack_from('>'+str(n)+'I',data,off+8)
    assert sum(sizes)==meta['bytes']
    return meta,sizes

def blocked(d,ms):
    meta,sizes=extract(d)
    rate=meta['fps']
    # A request is live at t=0, and takes until t=ms. Count the
    # partial page from the last DIO plus all in-flight encoded samples.
    n=1+ms*rate//1000
    sums=[0,*itertools.accumulate(sizes)]
    occupied=[sums[k+n]-(sums[k]&~4095) for k in range(len(sizes)-n+1)]
    first=sum(sizes[:n])
    return dict(rate=rate,frames=len(sizes),window=n,windows=len(occupied),
                max_encoded_frame=max(sizes),observed_queue=meta['queue_max'],
                observed_stall_ms=meta['write_ms_max'],observed_drops=meta['dropped'],
                first_MiB=round(first/2**20,2),max_MiB=round(max(occupied)/2**20,2),
                over={cap:sum(1 for x in occupied if x>(cap<<20)) for cap in CAPS})

def main():
    source=B/'r-isolated'
    h,*rows=map(json.loads,(source/'frames.jsonl').read_text().splitlines())
    peaks=[(r['native_id'],round((r['arrival_mono_ns']-h['recording_enable_before_ns'])/1e6,1))
           for r in rows if r['prepare_rc']]
    largest=max(extract(source)[0]['write_ms_max'],1)
    dirs=[B/name for name in ['r-plain','r-human','r-isolated','s/acceptance/24','s/acceptance/25','s/acceptance/30']]
    results={ms:{str(d.relative_to(B)):blocked(d,ms) for d in dirs} for ms in (200,337,500,largest)}
    assert len(peaks)==extract(source)[0]['slot_wait_timeout']
    report=dict(kind='model from actual MOV sizes; not simulated drop counts or proof of device headroom',
                largest_observed_ms=largest,failed_prepare_ids_and_ms=peaks,windows=results)
    (HERE/'stall-windows.json').write_text(json.dumps(report,indent=2)+'\n')
    for name,v in results[largest].items():
        print(name,v['window'],v['max_MiB'],v['over'][64],v['windows'],v['observed_drops'])
if __name__=='__main__':main()
