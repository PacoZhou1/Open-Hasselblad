"""Offline MOV, production writer + scheduler with injected linear planes. No sockets."""
import subprocess,json,hashlib,tempfile
from pathlib import Path
from pressure import HERE,OUT,STAGE,LOCAL,SOURCES,NAMES,sha,np,sequence
from motion import one
receipt=json.loads((OUT/'receipt.json').read_text())
assert all(sha(STAGE/name)==v for name,v in receipt['sources'].items())
baseline=json.loads((OUT/'pressure.json').read_text())
assert baseline['impl']==sha(STAGE/'prr_view.c')
sites=np.array(sorted(set(json.loads((LOCAL/'shutter-20261213/private/col-projected.json').read_text())[0])),'<u4')
assert len(sites)==5091

def build(d,sanitizer):
    seed=(HERE.parents[3]/'quality-20261214/test_playback_io.c').read_text()
    seed=seed[:seed.index('int duss_hal_msdec_decstrm(')]
    seed=seed.replace('PRR_DHDR_WIDTH,64','PRR_DHDR_WIDTH,3888').replace('PRR_DHDR_HEIGHT,48','PRR_DHDR_HEIGHT,2912')
    (d/'test.c').write_text(seed+(HERE/'native.inc').read_text())
    src=one((STAGE/'prr_play.c').read_text(),'"/tmp/x2v-prr-motion"','"motion"')
    src=one(src,'if(fstatvfs(motion.fd,&fs))','extern int test_statvfs(int,struct statvfs*);if(test_statvfs(motion.fd,&fs))')
    (d/'prr_play.c').write_text(src)
    subprocess.run(['clang','-std=c11','-O1','-g','-D_DARWIN_C_SOURCE','-DX2V_GALLERY_METADATA','-DX2V_LOCAL_DPC',
        '-fsanitize='+sanitizer,'-fno-sanitize-recover=all','-I',STAGE,d/'test.c',
        *[STAGE/(n+'.c') for n in ('prr_movr','prr_view','oem_spotmap','hdr_frame','publish')],
        '-o',d/'probe'],check=True)

def read_ppm(f,large=False):
    b=f.read_bytes()
    h=b'P6\n972 728\n255\n' if large else b'P6\n486 364\n255\n'
    assert b.startswith(h) and len(b)==len(h)+486*364*3*(4 if large else 1),f
    return hashlib.sha256(b[len(h):]).hexdigest()

def run(d,name,mode):
    clip=d/('X2V_PRR_20261216_'+name+'.mov')
    clip.symlink_to(SOURCES/name/'fullspeed.mov')
    play=d/'play';play.mkdir()
    motion=d/'motion';still=d/'still';ack=motion/'ack'
    refs=[r for r in baseline['frames'] if r['clip']==name]
    keep={};posted=[];skipped=[];maxslots=0;high=0
    with subprocess.Popen([d.parent/'probe',clip.name,mode],cwd=d,stdin=subprocess.PIPE,stdout=subprocess.PIPE)as proc:
        def reply():
            proc.stdin.write(b'x');proc.stdin.flush()
        def recv():
            s=proc.stdout.readline()
            assert s,('premature exit',proc.poll())
            return s.decode().split()
        try:
            proc.stdin.write(sites.tobytes())
            for k,index,raw,p in sequence(name):
                ref=refs[k]
                assert ref['index']==index and ref['seq']==k
                proc.stdin.write(p.tobytes());proc.stdin.write(memoryview(raw).cast('B'));proc.stdin.flush()
                if mode=='pipeline':continue
                msg=recv()
                assert msg[:3]==['frame',str(k),str(k+1)],msg
                serial=(play/'serial').read_text().splitlines()
                assert serial[:2]==[str(k+1),clip.name]
                rgb=read_ppm(play/f'bank{(k+1)%4}.ppm',k==89)
                if k<89:assert rgb==ref['sdr'] and int(msg[3])==ref['repairs'],(k,rgb,msg,ref)
                if mode=='plain' or (mode=='stress' and k>=75) or k==89:
                    assert len(serial)==2 and msg[4]=='0' and not list(motion.glob('*.ppm'))
                    if mode=='plain' or mode=='stress':assert not motion.exists()
                    reply();continue
                assert len(serial)==3 and motion.is_dir()
                kind,s,i=serial[2].split();s=int(s);assert int(i)==k
                if kind=='M1':
                    assert s>high and msg[4]=='1'
                    high=s;posted.append(k);keep[s]=ref
                else:
                    assert kind=='M0' and high==s
                    skipped.append(k)
                live={int(f.stem[5:]) for f in motion.glob('base-*.ppm')}
                assert live=={int(f.stem[5:]) for f in motion.glob('gain-*.ppm')} and len(live)<=3
                maxslots=max(maxslots,len(live))
                for j in live:
                    for tag in ('base','gain'):assert read_ppm(motion/f'{tag}-{j}.ppm')==keep[j][tag],(k,j,tag)
                if kind=='M1':assert high in live
                if mode=='stress' and k<=12:
                    assert live==set(range(1,min(k+2,4)))
                    if 2<=k<=9:
                        broken=['M1 3 0 0','M1 9 0 0 0\n','M1 3 1 1 0\n','M1 3 1 0 4\n',
                                'M1 3 0 0 0\n!','M1 3 0 0 -1\n','M1 0 0 0 0\n','M1 2147483648 0 0 0\n']
                        ack.write_text(broken[k-2])
                    if k==12:ack.write_text('M1 3 1 3 0\n')
                elif mode=='stress' and k==13:
                    assert live=={1,3}
                    ack.write_text('M1 3 1 0 0\n')
                else:
                    if mode=='stress' and k==14:assert live=={1,high}
                    ack.write_text(f'M1 {high} 0 0 0\n')
                reply()
            msg=recv()
            assert msg[0]=='end';serial=int(msg[1]);assert serial>high
            assert not list(motion.glob('*.ppm'))
            f=json.loads((still/f'ready-{serial}.json').read_text())
            assert f['source']==clip.name and f['generation']==90 and f['frameIndex']==89
            for tag in ('base','gain'):read_ppm(still/f[tag],True)
            if mode=='stress':
                assert skipped==list(range(3,14))+list(range(35,41)),skipped
                assert maxslots==3 and 14 in posted and 41 in posted
            if mode=='full':assert not skipped and posted==list(range(89))
            reply();assert proc.wait(timeout=10)==0
            assert not motion.exists() and not still.exists()
        finally:
            if proc.poll() is None:proc.kill()
    return dict(name=name,mode=mode,start=refs[0]['index'],end=refs[-1]['index'],decode_count=90,
                checked_pairs=len(posted),peak_slots=maxslots,m0=skipped,static_end=serial,clean=True)

if __name__=='__main__':
    info=dict(scope='Offline MOV byte check, injected Bayer decoder, scheduler forced due per frame. Not device fps.',
              arm_sha256=receipt['sha256'],pixel_run=sha(OUT/'pressure.json'))
    with tempfile.TemporaryDirectory(dir=OUT)as tmp:
        d=Path(tmp)
        for san,modes in [('address,undefined',[*[(n,'full')for n in NAMES],('174240','stress'),('174240','plain')]),
                          ('thread',[('172827','pipeline'),('172827','stress')])]:
            build(d,san);info[san]=[]
            for n,mode in modes:
                work=d/f'{san}-{n}-{mode}';work.mkdir()
                row=run(work,n,mode)
                print(san,row,flush=True);info[san].append(row)
                (OUT/'native.json').write_text(json.dumps(info,indent=2)+'\n')
