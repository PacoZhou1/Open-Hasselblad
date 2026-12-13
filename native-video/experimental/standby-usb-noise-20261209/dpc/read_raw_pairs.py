"""Collect a bounded movie prefix/tail through an SSD read FIFO; quantify actual decoded Bayer hot points."""
import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[4]
LOCAL=ROOT/'local-verification'
DATA=LOCAL/'video-standby-usb-noise-20261209'
sys.path[:0]=[str(LOCAL/'gyro-ibis-20261117'),str(LOCAL),str(Path(__file__).resolve().parent.parent/'oem')]
from device_ops import adb,connect,q
from audit_oem_map import decode_col_slice,decode_zoom_prefix,footprint

D='/blackbox/x2v-dpc-trial-20261209'
DEC=LOCAL/'false-colour-20261110/decoder/ffmpeg'
W,H=3888,2912
N=6
PREFIX_BYTES=56<<20

def take(c, clip, dest, kind, count):
    fifo=D+'/prefix.fifo'
    q(c,f'rm -f {fifo};mkfifo {fifo};chmod 644 {fifo}')
    cmd=f"toybox nohup setsid sh -c 'exec {kind} -c {count} {clip} >{fifo}' >/dev/null 2>&1 & echo $!"
    pid=q(c,cmd)
    assert pid.isdigit(),pid
    try:
        adb('shell','p=$(pidof adbd);echo '+pid+' >/acct/uid_0/pid_$p/cgroup.procs')
        buf=adb('exec-out','cat',fifo,timeout=35)
        assert len(buf)==count,(clip,len(buf),count)
        dest.write_bytes(buf)
    finally:
        q(c,f'kill -TERM {pid} 2>/dev/null;rm -f {fifo};true')

def sample(run, tag, out):
    request=f'{D}/run-{run}/{tag}.clip'
    clip=adb('exec-out','cat',request).decode().strip()
    if not re.fullmatch(r'/mnt/media_rw/ssd/X2V_RAW/X2V_PRR_[0-9_]+\.mov',clip):
        raise ValueError(clip)
    head=out/(tag+'.sample-head')
    tail=out/(tag+'.sample-tail')
    if not (head.exists() and head.stat().st_size >= PREFIX_BYTES and tail.exists()):
        with connect(verify_identity=False) as c:
            size=int(q(c,'stat -c %s '+clip))
            if not head.exists() or head.stat().st_size!=min(PREFIX_BYTES,size):
                take(c,clip,head,'head',min(PREFIX_BYTES,size))
            if not tail.exists():
                take(c,clip,tail,'tail',min(256<<10,size))
    prefix=out/(tag+'.prefix.mov')
    h=bytearray(head.read_bytes()); t=tail.read_bytes(); i=0
    while i+16<=len(h):
        n,name=struct.unpack_from('>I4s',h,i); size=struct.unpack_from('>Q',h,i+8)[0] if n==1 else n
        if name==b'mdat':
            struct.pack_into('>Q' if n==1 else '>I',h,i+(8 if n==1 else 0),len(h)-i)
            break
        assert size>=8;i+=size
    else:raise ValueError('mdat not in prefix')
    j=t.rfind(b'moov')-4
    assert j>=0 and j+struct.unpack_from('>I',t,j)[0]==len(t)
    prefix.write_bytes(h+t[j:])
    movie=out/(tag+'.first-samples.mov')
    subprocess.run(['ffmpeg','-v','error','-i',str(prefix),'-c','copy','-frames:v',str(N),'-y',str(movie)],capture_output=True,check=True)
    return movie

def anchors():
    p=DATA/'oem-private';tier=set()
    for f in p.glob('col-block-*-spot-tail.bin'):
        k=int(f.name.split('-')[2]);tier.update(decode_col_slice(f.read_bytes(), k)[0])
    zoom=set(decode_zoom_prefix((p/'imx861lvbpc_zoom.json.first64k').read_bytes()))
    d=json.loads((DATA/'raw-spike-scan.json').read_text())
    first=next(iter(d['per_clip'].values()))
    return [(phase,x,y,bool((tier&zoom)&footprint(x,y))) for phase,xs in first.items()
            for x,y,gap in xs['examples_xy_and_min_gap'] if zoom&footprint(x,y)]

def analyze(movie):
    sites=anchors()
    values=[[] for _ in sites];floor=[]
    with subprocess.Popen([str(DEC),'-v','error','-i',str(movie),'-frames:v',str(N),'-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
        for i in range(N):
            b=p.stdout.read(W*H*2)
            if len(b)!=W*H*2:
                raise RuntimeError(f'{movie.name}: only {i} planes: {p.stderr.read().decode()}')
            a=np.frombuffer(b,'<u2').reshape(H,W)
            if i<2: continue
            floor.append(float(np.median(a[32:-32:16,32:-32:16])))
            for j,(_,x,y,_) in enumerate(sites):
                patch=a[y-2:y+3:2,x-2:x+3:2].reshape(-1).astype(np.int32)
                values[j].append(int(patch[4]-np.delete(patch,4).max()))
        assert p.wait()==0,p.stderr.read().decode()
    rows=[{'phase':phase,'x':x,'y':y,'both_oem_tables':known,'residual_median':float(np.median(r)),
           'residual_min':min(r),'residual_max':max(r)} for (phase,x,y,known),r in zip(sites,values)]
    return {'decoded_frames':N,'measured_frames':N-2,'mean_black_region_floor':float(np.mean(floor)),'anchors':rows}

if __name__=='__main__':
    ap=argparse.ArgumentParser(__doc__)
    ap.add_argument('run');ap.add_argument('tags',nargs='+')
    a=ap.parse_args()
    output=DATA/'device-dpc'/'decoded';output.mkdir(exist_ok=True)
    for tag in a.tags:
        m=sample(a.run,tag,output)
        all=analyze(m)
        (output/(tag+'.bayer.json')).write_text(json.dumps(all,indent=2)+'\n')
        print(tag, 'decoded',N,'all stationary anchors>=2048',sum(x['residual_min']>=2048 for x in all['anchors']),
              'matched to both OEM tables',[(x['x'],x['y'],x['residual_median']) for x in all['anchors'] if x['both_oem_tables']],flush=True)
