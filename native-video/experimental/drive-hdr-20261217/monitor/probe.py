"""Host-only verification. Only archived source media + declared local fixtures."""
import ctypes as ct
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import hashlib
import struct
from pathlib import Path
import numpy as np
from derive import EXP,OUT,LOCAL,ROOT,HERE,RELEASE,ROLL,PRE,core,sha
sys.path.insert(0,str(ROLL))
from host import SITES,read_frames,movie_table

CLASS=EXP/'x2v-bugfix-20261110/rx24trackingfused/prr_pre_classonly.c'
SRC=RELEASE/'player-detail/src'
HDR=b'P6\n486 364\n255\n'
SECURE=9007199254740991


def compile_host(tmp,rate):
    core(tmp)
    trial=(OUT/'v3/fast/24/resident.c').read_text()
    a=trial.index('static int map_copy(')
    (tmp/'borrow.inc').write_text(trial[a:trial.index('\n}',a)+2]+'\n')
    module=tmp/('host%d.dylib'%rate)
    cmd=['clang','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-function','-O3','-dynamiclib',
         '-D_DARWIN_C_SOURCE','-I',tmp,'-I',ROLL,'-I',SRC,'-I',PRE,'-I',EXP/'prr-metadata-20261116c',
         HERE/'harness.c',CLASS if rate!=30 else PRE/'prr_pre.c','-o',module]
    subprocess.run(cmd,cwd=tmp,check=True,env=dict(os.environ,TMPDIR=str(tmp),CLANG_MODULE_CACHE_PATH=str(tmp/'cache')))
    lib=ct.CDLL(str(module))
    v,i,n,u=ct.c_void_p,ct.c_int,ct.c_size_t,ct.c_uint64
    for key,params in dict(init=[v,i],tick=[],gate=[],renew=[u],cut=[],resume=[],idle=[i],now=[],bytes=[],
                           offer=[v,v,i,u,i],raster=[v,n,v,i,v],callback=[v,v,i,i,u,i],
                           hal=[v,v,i,i,i,v]).items():
        fn=getattr(lib,'host_'+key)
        fn.argtypes=params
        fn.restype=u if key in ('now','bytes') else None if key in ('cut','resume') else i
    sites=np.array(sorted(set(json.loads(SITES.read_text())[0])),dtype='u4')
    assert len(sites)==5091
    assert lib.host_init(sites.ctypes.data,len(sites))
    return lib


class Monitor:
    def __init__(self,tmp,rate=24):
        self.tmp=tmp
        self.lib=compile_host(tmp,rate)
        self.out=tmp/'out'
        self.run=tmp/'run'
        self.live=tmp/'live'
        for sub in (self.out,self.run,self.live):sub.mkdir()
        (self.live/'session').write_text('up\n')
        (self.live/'service.pid').write_text('72\n')
        self.lease=0
        self.state()
        self.new()

    def state(self,**kw):
        doc=dict(schema=1,boot_pending=0,backend_ready=True,gui_ready=True,fresh=True,
            mode='video',session='up',job_kind='',phase='idle',source_pid=72,profile_id='raw_3920_2946_24',
            usb_hold=False,temperature_status='moderate',codec='prores_raw',uptime=500)
        doc.update(kw)
        (self.run/'state.json').write_text(json.dumps(doc,separators=(',',':')))

    def new(self):
        old=max(self.lease,self.lib.host_now())
        while self.lib.host_now()<=old: pass
        self.lease=self.lib.host_now()
        self.refresh()
        assert self.lib.host_gate()

    def refresh(self):
        (self.out/'request').write_text('L1 72 %d %d\n'%(self.lease,self.lib.host_now()))
        return self.lib.host_tick()

    def read(self):
        serial=self.out/'serial'
        if not serial.exists():return [0]*7
        p=serial.read_text().strip().split()
        assert len(p)==8 and p[0]=='L1'
        return [int(v) for v in p[1:]]

    def ack(self,seq):
        (self.out/'ack').write_text('L1 72 %d %d\n'%(self.lease,seq))

    def pair(self,k):
        planes=[]
        for name in ('base','gain'):
            body=(self.out/(name+str(k)+'.ppm')).read_bytes()
            assert body.startswith(HDR)
            planes.append(np.frombuffer(body[len(HDR):],'u1').reshape(364,486,3))
        rgb,gain=planes
        assert np.array_equal(gain[...,0],gain[...,1]) and np.array_equal(gain[...,0],gain[...,2])
        return rgb,gain[...,0]

def phase_means(frame):
    plane=frame[:,:3888].reshape(364,4,2,486,4,2)
    return ((plane.sum((1,4),dtype='i4')+8)//16).transpose(0,2,1,3).reshape(364,486,4)


def pct(a):
    return [round(float(x),4) for x in np.percentile(a,[50,95,100])]


def rawpair(m,rate):
    name='1274397834179' if rate==24 else '656334445211'
    src=LOCAL/'rawpair-20261017'/('rawpair_'+name)
    info=json.loads((src/'pair.json').read_text())
    raw=np.fromfile(src/'source.u16','<u2').reshape(2946,3968)
    ref=np.fromfile(src/'preprocessed.u16','<u2').reshape(2912,3968)
    input_digest=hashlib.sha256(raw).hexdigest()
    expected=phase_means(ref)
    buf=np.empty((364,486,4),dtype='u2');black=ct.c_float()
    elapsed=[]
    for i in range(27):
        m.refresh()
        t=time.perf_counter_ns()
        ok=m.lib.host_raster(raw.ctypes.data,raw.nbytes,buf.ctypes.data,i>0,ct.byref(black))
        elapsed.append((time.perf_counter_ns()-t)/1e6)
        assert ok and abs(black.value-info['black'])<.0001
        if not i:
            assert np.array_equal(buf,expected)
            before=buf.copy()
    assert input_digest==hashlib.sha256(raw).hexdigest()
    return dict(raw_sha256=input_digest,archived_pair=name,reference_sha256=sha(src/'preprocessed.u16'),
                reference_policy='only odd columns' if rate==24 else 'whole row, historical algorithm not a 30p capture',
                black=black.value,exact_phase_values=int(buf.size),
                warm_with_5091_oem_sites_ms_p50_p95_max=pct(elapsed[1:]),
                changed_from_uncorrected_mean=int(np.count_nonzero(before!=buf))),raw


def reference(raw,meta):
    sys.path.insert(0,str(EXP/'recovery-20261216/audit-hdr'))
    import photo_bridge as pb
    phase=phase_means(raw)
    r,g1,g2,b=np.moveaxis(phase.astype('f8'),-1,0)
    a=np.stack((r,(g1+g2)*.5,b),-1)
    xyz=pb.mul((a-256.)/65279.*meta[-1]*[meta[0],1,meta[1]],meta[2:11].reshape(3,3))
    x,fade=pb.guard(pb.mul(xyz,pb.TO_P3),pb.mul(xyz,pb.TO_709),np.sort(phase.astype('f8'),axis=-1))
    peak=x.max(axis=-1)
    def curve(v):return 1-(3*v-1)/(4*v-1)**2
    base=peak.copy();full=peak.copy()
    base[peak>.5]=curve(peak[peak>.5])
    full[peak>12]=8+8*curve((peak[peak>12]-8)/8)
    f=peak>.5
    scale=np.ones_like(base);scale[f]=base[f]/peak[f]
    gain=np.zeros_like(base);gain[f]=np.log2(full[f]/base[f])/4
    rgb=np.clip(x*scale[...,None],0,1)
    # Quantize the LUT index only. The transfer and gain are double precision.
    rgb=np.round(255*np.power(np.rint(rgb*65535)/65535,1/2.2))
    return rgb,np.round(gain*255)

def scene(m,path,archive,count,proof,rate):
    elapsed=[];checks=[];ids=[];digests=[]
    table=movie_table(path)
    with path.open('rb') as f:
        f.seek(max(0,path.stat().st_size-131072))
        tail=f.read()
        scale=struct.unpack_from('>I',tail,tail.rindex(b'mdhd')+16)[0]
        step=struct.unpack_from('>I',tail,tail.rindex(b'stts')+16)[0]
        assert scale==rate*step
        m.new()
        for k,(index,raw,meta) in enumerate(read_frames(path,count=count,archive=archive)):
            ids.append(index)
            pos,size=table[k]
            f.seek(pos)
            digests.append(hashlib.sha256(f.read(size)).hexdigest())
            m.refresh()
            # The originals don't carry HAL callback IDs. Use only the true
            # movie sample index + 1 and nominal clip time in the host fixture.
            n=index+1
            u=round(n*1000000/rate)
            t=time.perf_counter_ns()
            assert m.lib.host_offer(raw.ctypes.data,meta.ctypes.data,n,u,0)
            sampled=time.perf_counter_ns()
            assert m.lib.host_tick()
            finished=time.perf_counter_ns()
            row=m.read()
            assert row[0]==72 and row[1]==m.lease and row[4:6]==[n,u],(row,n)
            rgb,gain=m.pair(row[3])
            m.ack(row[2])
            elapsed.append([(sampled-t)/1e6,(finished-sampled)/1e6,(finished-t)/1e6])
            if k in (0,count//2,count-1):
                a,b=reference(raw,meta)
                rb,rg=int(abs(rgb-a).max()),int(abs(gain-b).max())
                assert rb<=2 and rg<=1,(rb,rg)
                checks.append(dict(index=index,packet=digests[-1],wb=meta[:2].tolist(),
                                   camera_to_xyz=meta[2:11].tolist(),gain=float(meta[-1]),
                                   max_abs_code=[rb,rg],gain_nonzero=int((gain>0).sum())))
                if k==0:
                    folder=proof/f'sample{rate}'
                    folder.mkdir()
                    for name in ('base','gain'):
                        shutil.copyfile(m.out/(name+str(row[3])+'.ppm'),folder/(name+'.ppm'))
                    (folder/'source.json').write_text(json.dumps(dict(origin=str(path.relative_to(ROOT)),
                        scope='decoded MOV sample; no HAL IDs or hardware capture clock',**checks[-1]),indent=2)+'\n')
    assert len(elapsed)==count
    return dict(movie=str(path.relative_to(ROOT)),source_fps=rate,from_index=ids[0],through_index=ids[-1],
                count=count,verified_packet_list=archive,packet_digest_list=digests,checked=checks,
                host_ms_p50_p95_max=dict(zip(['sample','render_and_stage','combined'],map(pct,zip(*elapsed)))))

def faults(m,sensor,frame,meta):
    lib=m.lib
    passed=[]
    def expect(cond,name):
        assert cond,name
        passed.append(name)
    def offer(i,bayer=frame,parameters=meta,age=0):
        return lib.host_offer(bayer.ctypes.data,parameters.ctypes.data,i,1000000+i*41667,age)
    def callback(i,fail=0,ok=1):
        return lib.host_callback(sensor.ctypes.data,meta.ctypes.data,fail,i,1000000+i*41667,ok)
    m.new()
    for key,val in [('fresh',False),('backend_ready',False),('gui_ready',False),('mode','photo'),
                    ('session','down'),('source_pid',73),('temperature_status','high'),
                    ('temperature_status','unknown'),('uptime',497),('uptime',501),
                    ('phase','recording'),('phase','starting'),('phase','exiting'),('usb_hold',True),
                    ('profile_id','raw_3920_2946_50'),('job_kind','switch'),('codec','h264')]:
        m.state();m.new()
        m.state(**{key:val})
        expect(not m.refresh() and not lib.host_gate(),f'{key}={val}')
    m.state()
    for f in (m.live/'drive-lost',m.run/'shutdown-requested',m.live/'video-afc.stop'):
        m.new()
        f.touch()
        expect(not m.refresh() and not lib.host_gate(),f.name)
        f.unlink()
    m.new()
    before_renew=lib.host_now()
    time.sleep(.003)
    (m.out/'request').write_text(f'L1 72 {m.lease} {lib.host_now()}\n')
    expect(lib.host_renew(before_renew) and lib.host_tick() and lib.host_gate(), 'concurrent heartbeat')
    for code in ('zero','missing','foreign','expired','future','overflow','trailing'):
        m.new()
        now=lib.host_now()
        text={'zero':'0','missing':'','foreign':f'L1 99 {m.lease} {now}',
              'expired':f'L1 72 {m.lease} {now-1001}','future':f'L1 72 {m.lease} {now+1000}',
              'overflow':f'L1 72 {SECURE+1} {now}','trailing':f'L1 72 {m.lease} {now} garbage'}[code]
        (m.out/'request').write_text(text)
        expect(not lib.host_tick() and not lib.host_gate(),'bad lease '+code)
    m.new()
    before=m.read()[2]
    for i,label in enumerate(('no WB','no AE','WB changes','missing preview gain','gain differs'),1):
        m.refresh()
        expect(not callback(i,i),label)
    m.refresh()
    assert callback(10)
    lib.host_cut()
    expect(not lib.host_tick() and m.read()[2]==before and not lib.host_gate(),'cut before publication')
    lib.host_resume()
    expect(not m.refresh() and not lib.host_gate(),'no auto resume on stale lease')
    m.new()
    assert callback(11)
    m.state(temperature_status='high')
    expect(not lib.host_tick() and m.read()[2]==before,'hot after capture')
    m.state()
    expect(not m.refresh() and not lib.host_gate(),'old lease blocked after cool down')
    m.new()
    expect(not callback(12,ok=0) and not m.refresh() and m.read()[2]==before,'failed HAL unmap')
    m.new()
    assert offer(13,age=101)
    lib.host_tick()
    expect(m.read()[2]==before,'late frame')
    bad=meta.copy();bad[2:11]=0
    assert offer(14,parameters=bad)
    lib.host_tick()
    expect(m.read()[2]==before,'singular matrix')
    bad=meta.copy();bad[-1]=float('nan')
    assert offer(15,parameters=bad)
    lib.host_tick()
    expect(m.read()[2]==before,'NaN gain')
    m.new()
    expect(offer(20) and offer(21) and not offer(22),'two cells bounded')
    lib.host_tick()
    expect(m.read()[4]==21,'newest wins')
    for i in (23,24):
        m.refresh();assert offer(i);lib.host_tick()
    last=m.read()
    locks={p.name:sha(p) for p in m.out.glob('*.ppm')}
    expect(len(locks)==6 and not (m.refresh() and lib.host_gate()) and not offer(25),'three slots block')
    for label,text in [('different lease',f'L1 72 {m.lease-1} {last[2]}'),
                       ('future ACK',f'L1 72 {m.lease} {last[2]+1}'),
                       ('different owner',f'L1 90 {m.lease} {last[2]}')]:
        (m.out/'ack').write_text(text)
        m.refresh()
        expect(not lib.host_gate() and m.read()==last,label)
    for label,ack in [('truncated',f'D1 72 {m.lease} {last[2]}'),
                      ('wrong pid',f'D1 99 {m.lease} {last[2]}.'),
                      ('old epoch',f'D1 72 {m.lease-1} {last[2]}.'),
                      ('future',f'D1 72 {m.lease} {last[2]+1}.'),
                      ('trailing',f'D1 72 {m.lease} {last[2]}.1')]:
        (m.out/'ack').write_text(ack)
        m.refresh()
        expect(not lib.host_gate() and m.read()==last, 'reject discard '+label)
    expect(locks=={p.name:sha(p) for p in m.out.glob('*.ppm')},'held images unchanged')
    m.ack(last[2]-2)
    m.refresh()
    assert lib.host_gate() and offer(26)
    lib.host_tick()
    expect(m.read()[2]==last[2]+1 and m.read()[3]==(last[3]+1)%3,'reuse only retired slot')
    m.ack(last[2]+1)
    m.refresh()
    assert offer(27)
    m.new()
    expect(m.read()[4]==26,'late old lease discarded')
    return passed

def hal_cases(m,src,meta):
    names=['normal','size error','short buffer','map denied','null mapping','sync failed',
           'unmap failed','missing handle','overlapping callbacks']
    results={}
    initial=hashlib.sha256(src).hexdigest()
    for mode in (2,3):
        rows={}
        for err,name in enumerate(names):
            m.new()
            out=np.empty(8,'u4')
            rc=m.lib.host_hal(src.ctypes.data,meta.ctypes.data,err,60+mode*10+err,mode,out.ctypes.data)
            get,mapped,sync,unmap,hist,pvr,permitted,queued=map(int,out)
            assert unmap==int(err in (0,4,5,6) or (err==8 and mode==2))
            assert sync==int(err in (0,5,6) or (err==8 and mode==2))
            assert queued==int(err==0)
            assert (rc==0)==(err==0 or err==8 and mode==2)
            assert hist==pvr==int(mode==2 and err in (0,6,8))
            assert permitted==int(err in (0,8))
            m.lib.host_tick()
            rows[name]=dict(size=get,map=mapped,sync=sync,unmap=unmap,hist=hist,thumb=pvr,
                            queued=queued,permitted=permitted)
        results['shared' if mode==2 else 'extra']=rows
    assert initial==hashlib.sha256(src).hexdigest()
    return results


def main(proof):
    proof.mkdir()
    prev=Path.cwd()
    result=dict(scope='CPU host only. Device service, request, sequence and callback clocks simulated. '
                       'PRRF metadata read from each packet. No frame-rate, calibration or display claim.',
                inputs=dict(livewatch=sha(EXP/'recovery-20261216/audit-af/dr-sensor/livewatch/livewatch.c'),
                            rolloff=sha(ROLL/'x2v_rolloff.h'),device=sha(HERE/'device.inc'),wire=sha(HERE/'wire.inc'),
                            sensor=sha(HERE/'raster.inc')))
    clip24=LOCAL/'rawpair-20261017/classonly-24fps.mov'
    clip30=RELEASE/'afternoon/174240/fullspeed.mov'
    for mode in (24,30):
        with tempfile.TemporaryDirectory(dir=OUT) as sub:
            try:
                os.chdir(sub)
                m=Monitor(Path(sub),mode)
                row,sensor=rawpair(m,mode)
                result['raw_'+str(mode)]=row
                if mode==24:
                    result['working_bytes']=m.lib.host_bytes()
                    _,a,b=list(read_frames(clip24,count=1))[0]
                    result['faults']=faults(m,sensor,a,b)
                    result['hal_cases']=hal_cases(m,sensor,b)
                    result['scene24']=scene(m,clip24,False,104,proof,24)
                    result['scene30']=scene(m,clip30,True,90,proof,30)
            finally:
                os.chdir(prev)
    (proof/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(proof/'report.json',len(result['faults']))
    for k in ('scene24','scene30'):
        print(k,result[k]['count'],result[k]['host_ms_p50_p95_max'],[r['max_abs_code'] for r in result[k]['checked']])


if __name__=='__main__':
    name=sys.argv[1]
    assert Path(name).name==name and name not in ('..','.')
    main(OUT/name)
