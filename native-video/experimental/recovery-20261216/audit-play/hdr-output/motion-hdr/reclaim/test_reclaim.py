"""Keep current and pending images live. Sweep the delay of replacing the front."""
import json,os,subprocess,sys,tempfile,types
from pathlib import Path
from reclaim import HERE,BASE,STAGE,OUT,sha
sys.path.insert(0,str(HERE.parent))
import test_native as old
from pressure import sequence,NAMES,SOURCES
os.environ.update(TMPDIR=str(OUT),CLANG_MODULE_CACHE_PATH=str(OUT/'modules'))
receipt=json.loads((OUT/'receipt.json').read_text())
assert all(sha(STAGE/k)==sig for k,sig in receipt['sources'].items())
assert receipt['parent']==sha(BASE/'x2v_prr_play') and receipt['sha256']==sha(OUT/'x2v_prr_play')
assert all(receipt['sources'][k]==sig for k,sig in old.receipt['sources'].items() if k!='prr_play.c')

def prepare(d,candidate,sanitizer):
    ns={**vars(old),'STAGE':STAGE if candidate else BASE/'src'}
    types.FunctionType(old.build.__code__,ns)(d,sanitizer)

def run(d,name,delay,candidate,stress=False):
    clip=d/('X2V_PRR_20261216_'+name+'.mov')
    clip.symlink_to(SOURCES/name/'fullspeed.mov')
    play=d/'play';play.mkdir()
    motion=d/'motion';still=d/'still';ack=motion/'ack'
    refs=[r for r in old.baseline['frames'] if r['clip']==name]
    high=front=peak=0;pending=[];keep={};skipped=[];posted=[]
    with subprocess.Popen([d.parent/'probe',clip.name,'stress'if stress else 'delay'],cwd=d,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        def reply():
            p.stdin.write(b'x');p.stdin.flush()
        try:
            p.stdin.write(old.sites.tobytes())
            for k,index,raw,params in sequence(name):
                p.stdin.write(params.tobytes());p.stdin.write(memoryview(raw).cast('B'));p.stdin.flush()
                line=p.stdout.readline().decode().split()
                assert line[:3]==['frame',str(k),str(k+1)]
                serial=(play/'serial').read_text().splitlines()
                assert serial[:2]==[str(k+1),clip.name]
                rgb=old.read_ppm(play/f'bank{(k+1)%4}.ppm',k==89)
                if k<89:assert rgb==refs[k]['sdr'] and int(line[3])==refs[k]['repairs']
                if k==89 or (stress and k>=75):
                    assert len(serial)==2 and line[4]=='0' and not list(motion.glob('*.ppm'))
                    reply();continue
                kind,num,j=serial[2].split();num=int(num);assert int(j)==k
                if kind=='M1':
                    assert num>high and line[4]=='1'
                    high=num;pending.append((high,k+delay));posted.append(k);keep[high]=refs[k]
                else:
                    assert kind=='M0' and num==high;skipped.append(k)
                live={int(f.stem[5:]) for f in motion.glob('base-*.ppm')}
                assert live=={int(f.stem[5:]) for f in motion.glob('gain-*.ppm')} and len(live)<=3
                peak=max(peak,len(live))
                assert all(n in live for n,due in pending) and (not front or front in live)
                for n in live:
                    for tag in ('base','gain'):
                        assert old.read_ppm(motion/f'{tag}-{n}.ppm')==keep[n][tag],(k,n,tag)
                if stress and k<=12:
                    assert live==set(range(1,min(k+2,4)))
                    if 2<=k<10:
                        broken=['M1 3 0 0','M1 9 0 0 0\n','M1 3 1 1 0\n','M1 3 1 0 4\n',
                                'M1 3 0 0 0\n!','M1 3 0 0 -1\n','M1 0 0 0 0\n','M1 2147483648 0 0 0\n']
                        ack.write_text(broken[k-2])
                    if k==12:
                        pending=[];front=3;ack.write_text('M1 3 3 0 0\n')
                    reply();continue
                changed=False
                while pending and pending[0][1]<=k:
                    if front:changed=True
                    front=pending.pop(0)[0]
                if changed:
                    held=[front]+[n for n,due in pending];assert len(held)<=3
                    ack.write_text('M1 '+' '.join(map(str,[high]+held+[0]*(3-len(held))))+'\n')
                reply()
            final=p.stdout.readline().decode().split()
            assert final[0]=='end' and int(final[1])>high and not list(motion.glob('*.ppm'))
            reply();assert p.wait(timeout=15)==0
            assert not motion.exists() and not still.exists()
        finally:
            if p.poll() is None:p.kill()
    if stress:
        assert skipped==list(range(3,13))+list(range(35,40)),skipped
    else:
        expected=([89,89,60] if candidate else [89,60,45])[delay]
        assert len(posted)==expected
    return dict(name=name,candidate=candidate,delay=delay,stress=stress,peak=peak,frames=90,
                verified_pairs=len(posted),m0=skipped,clean=True)

if __name__=='__main__':
    report={'parent':receipt['parent'],'candidate':receipt['sha256'],
        'scope':'MOV + injected Bayer, one delayed front and pending leases. Forced due. No device FPS.',
        'latency':'Delay N keeps an incoming image for N further production intervals before releasing the front.'}
    with tempfile.TemporaryDirectory(dir=OUT)as t:
        base=Path(t)
        for san,candidate,tests in [('address,undefined',False,[(NAMES[0],1),(NAMES[1],2)]),
                ('address,undefined',True,[(NAMES[0],1),(NAMES[1],2),(NAMES[2],0),(NAMES[3],1)]),
                ('thread',True,[(NAMES[0],'pipeline'),(NAMES[1],'stress'),(NAMES[3],1)])]:
            root=base/(san+str(int(candidate)));root.mkdir()
            prepare(root,candidate,san)
            for n,case in tests:
                d=root/n;d.mkdir()
                if case=='pipeline':
                    row=old.run(d,n,'pipeline');row['candidate']=True
                else:
                    row=run(d,n,0 if case=='stress' else case,candidate,stress=case=='stress')
                print(san,row,flush=True)
                report.setdefault(san,[]).append(row)
                (OUT/'comparisons.json').write_text(json.dumps(report,indent=2)+'\n')
