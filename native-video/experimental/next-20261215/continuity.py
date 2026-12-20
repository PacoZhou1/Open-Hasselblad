"""Audit stored X2V receipts; never changes install gates or camera files."""
import re,json,struct,sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def require(ok,msg):
    if not ok:raise ValueError(msg)
def num(b,pos,fmt='I'):return struct.unpack_from('>'+fmt,b,pos)[0]
def chunk(b,typ):
    at=0;out=[]
    while at<len(b):
        require(at+8<=len(b),'short atom header')
        n=num(b,at)
        require(n>=8 and n<=len(b)-at,'bad atom size')
        if b[at+4:at+8]==typ:out.append(b[at+8:at+n])
        at+=n
    require(len(out)==1,'missing or repeated atom: '+repr(typ))
    return out[0]
def movie(tail,size,n,rate,total):
    # Only a complete, terminal moov in the single-track X2V layout qualifies.
    require(size>=len(tail) and len(tail)>=8 and total>0,'invalid file length')
    starts=[m.start()-4 for m in re.finditer(b'moov',tail) if m.start()>=4 and
            num(tail,m.start()-4)==len(tail)-m.start()+4]
    require(len(starts)==1,'incomplete moov: recapture a longer tail')
    at=starts[0]
    mvhd=chunk(tail[at+8:],b'mvhd')
    mdia=chunk(chunk(tail[at+8:],b'trak'),b'mdia')
    mdhd=chunk(mdia,b'mdhd')
    table=chunk(chunk(mdia,b'minf'),b'stbl')
    require(chunk(table,b'stsc')==struct.pack('>5I',0,1,1,1,1),'wrong chunk mapping')
    sizes=chunk(table,b'stsz');offset=chunk(table,b'co64')
    desc=chunk(table,b'stsd')
    ap=chunk(desc[8:],b'aprn')
    require(num(desc,4)==1 and struct.unpack_from('>HH',ap,24)==(3888,2912),'wrong codec or raster')
    require(num(sizes,4)==0 and num(sizes,8)==num(offset,4)==n and 0<n<1000000,'sample count')
    require(len(sizes)==12+4*n and len(offset)==8+8*n,'truncated sample table')
    a=np.frombuffer(sizes,dtype='>u4',offset=12).astype('int64')
    o=np.frombuffer(offset,dtype='>u8',offset=8).astype('int64')
    require(np.all(a>0) and np.all(o>0) and np.array_equal(np.diff(o),a[:-1]),'sample holes')
    require(int(o[-1])+int(a[-1])==size-len(tail)+at and int(a.sum())==total,'payload bytes')
    ts=chunk(table,b'stts')
    require(len(ts)==16 and num(ts,4)==1 and num(ts,8)==n and num(ts,12)>0,'time runs')
    for header in (mdhd,mvhd):
        require(len(header)>=20 and header[0] in (0,1),'unrecognized time header')
        scale=20 if header[0] else 12
        require(len(header)>=scale+(12 if header[0] else 8),'truncated time header')
        require(num(header,scale)==num(ts,12)*rate,'movie cadence')
        require(num(header,scale+4,'Q' if header[0] else 'I')==n*num(ts,12),'duration mismatch')
    return len(tail)-at

def extend_ids(path,h,ids,stamp):
    n=h['reserved']
    k=h['capacity']
    require(h['fps']==50 and k==len(ids)==len(stamp)==4096 and k<n<=92160,'tail range')
    require(path.stat().st_size==64+12*(n-k),'wrong clock length')
    raw=path.read_bytes()
    digest=struct.unpack_from('<8Q',raw)
    require(digest==(0x3130444947353258,h['pid'],h['clip'],h['clip_begin_mono_ns'],
          h['recording_enable_before_ns'],h['recording_disable_after_ns'],k,n),'stale clock')
    stamp.extend(np.frombuffer(raw,dtype='<u8',count=n-k,offset=64).tolist())
    ids.extend(np.frombuffer(raw,dtype='<u4',count=n-k,offset=64+8*(n-k)).tolist())

def audit(d):
    read=lambda n:json.loads((d/n).read_text())
    m=read('meta.json'); rate=m['fps'];n=m['frames']
    saved=read('saved.json' if (d/'saved.json').exists()else 'saved')
    quality=(d/('quality' if (d/'quality').exists() else 'stats')).read_text()
    h,*prefix=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    require(rate in (24,25,30,50) and h['fps']==rate and m['fourcc']=='aprn','invalid profile')
    require((m['width'],m['height'])==(3888,2912) and saved['codec']=='prores_raw','profile mismatch')
    require(not saved['copy_errors'] and m['bytes']==saved['bytes'],'saved payload mismatch')
    require(len(prefix)>1 and h['pid']>1,'no detailed trace')
    length=int((d/'size').read_text())
    moov=movie((d/'tail').read_bytes(),length,n,rate,m['bytes'])
    require(h['committed']==h['used']==len(prefix)==min(h['reserved'],h['capacity']) and
            h['overflow']==h['reserved']-len(prefix) and h['coverage_partial']==bool(h['overflow']),
            'uncommitted evidence')
    ids=[z['native_id'] for z in prefix]
    stamp=[z['source_us'] for z in prefix]
    if h['overflow'] and (d/'g50-ids.bin').is_file():
        extend_ids(d/'g50-ids.bin',h,ids,stamp)
    require(all(z['commit']==1 and z['callback_index']==i for i,z in enumerate(prefix)),'trace order')
    holes=sum(1 for z in prefix if z['prepare_rc']!=0)
    gap=sum(max(0,k-j-1) for j,k in zip(ids,ids[1:]))
    if gap or holes:raise ValueError(f'callback gaps={gap}, rejected={holes}')
    require(all(b==a+1 for a,b in zip(ids,ids[1:])),'repeated or reordered source')
    require(all(abs(b-a-1e6/rate)<600 for a,b in zip(stamp,stamp[1:])),'source cadence')
    require(n==h['reserved']==m['seen'] and all(saved[k]==n for k in
             ('seen','copied','submitted','harvested','written')),'stage mismatch')
    require(all(m[k]==saved[k]==0 for k in ('dropped','lost','error')) and
            saved['state']=='idle' and not m.get('slot_wait_timeout',0),'recording failure')
    path=Path((d/'clip').read_text().strip())
    require(saved['last_clip']==str(path.parent/'.x2v-staging'/path.stem),'wrong clip receipt')
    rows=re.findall(r'X2V_QUALITY clock samples=(\d+) first=(\d+) last=(\d+) breaks=(\d+) reversals=(\d+) span=(\d+) longest=(\d+)',quality)
    require(len(rows)==1,'need a single matched quality report')
    count,first,last,breaks,rev,span,peak=map(int,rows[0])
    require(n==count==last-first+1 and ids[0]==first and not breaks and not rev,'discontinuous aggregate')
    require(span>0 and span==m['source_span_raw']==saved['source_span_raw'] and
            abs((n-1)*1e6/span-rate)<.01 and abs(peak-1e6/rate)<600,'aggregate cadence')
    require(span>=stamp[-1]-stamp[0] and (len(ids)<n or span==stamp[-1]-stamp[0]),'trace mismatch')
    fields=re.findall(r'seen=(\d+) active=(\d+) bypass=(\d+) missing=(\d+) video_iso=(\d+):(\d+)',quality)
    require(len(fields)==1,'missing filter proof')
    seen,active,bypass,missing,lo,hi=map(int,fields[0])
    require(n==seen==active+bypass and not missing and 0<lo<=hi and
            0<=active<=n and (lo<800 or active==n),'incomplete filter')
    focus=all((d/k).is_file() and all(token in (d/k).read_text() for token in
          ['Afc(4)','RunningCont(3)','Human(1)','SlowBurst(6)','Override(3)']) for k in ['focus','end'])
    return dict(frames=n,rate=rate,first=first,last=last,prefix=len(prefix),not_detailed=h['overflow'],
       aggregate_continuous=True,full_detail=not h['overflow'],native_covered=len(ids),all_ids=len(ids)==n,
       moov_bytes=moov,peak_us=peak,iso=[lo,hi],
       active=active,high_iso_all=active==n and lo>=800,afc_human_bookends=focus,seconds=round(n/rate,3))
if __name__=='__main__':
    for f in sys.argv[1:]:
        print(f,json.dumps(audit(Path(f))))
