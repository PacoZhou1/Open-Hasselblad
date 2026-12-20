"""Decode each complete RAW packet once, process one common colour pipeline and four output variants."""
from response import HERE, ROOT, out, table, np, sys, json, hashlib
sys.path.insert(0,str(HERE.parent))
from render import TAKES,MID,H,W,AFTERNOON,SRC,SITES,DEC,sha,addr,sp,C,os,tempfile
SCR=out/'scratch'
SCR.mkdir(exist_ok=True)
def build():
    impl=(HERE.parent/'compare.c').read_text()
    impl=impl[:impl.index('            float before[3]')]
    impl=impl.replace('int pair709(', 'enum {PLANE=W*H*3/2};\nint render4(').replace(
       'uint16_t *yplane,uint16_t *cb,uint16_t *cr,uint64_t *metrics','uint16_t *dst,const float *bank,uint64_t *metrics')
    impl=impl.replace('sizeof(uint64_t)*3*2047','sizeof(uint64_t)*3*4*877').replace('float u[2]={0},v[2]={0};','float u[4]={0},v[4]={0};')
    impl+=(HERE/'lanes.inc').read_text()
    with tempfile.TemporaryDirectory(dir=SCR) as d:
        f=SCR/'build.c'; f.write_text(impl)
        o=SCR/'ab.dylib'
        sp.run(['clang','-O3','-std=c11','-Wall','-Wextra','-Werror','-dynamiclib',
            '-I',SRC,'-I',HERE.parents[1]/'rolloff',f,SRC/'oem_spotmap.c','-o',o],check=True,
            env={**os.environ,'TMPDIR':d,'CLANG_MODULE_CACHE_PATH':d})
        table().tofile(SCR/'tone.f32')
        print('built',sha(o),flush=True)
def clip(name):
    from host import read_frames
    lib=C.CDLL(str(SCR/'ab.dylib'))
    v=C.c_void_p
    lib.init709.restype=None;lib.init709()
    lib.render4.argtypes=[v,v,v,C.c_int,v,v,v];lib.render4.restype=C.c_int
    bank=np.fromfile(SCR/'tone.f32','f4')
    sites=np.array(sorted(set(json.loads(SITES.read_text())[0])),'u4')
    assert len(sites)==5091 and bank.size==65537*3
    buf=np.empty((4,H*3//2,W),'<u2');metrics=np.zeros((3,4,877),'u8')
    totals=np.zeros_like(metrics)
    dest=SCR/name;dest.mkdir(exist_ok=True)
    files=[(dest/f'{j}.yuv').open('wb') for j in range(4)]
    seq=[];key=set();fix=0
    try:
        for fid,raw,m in read_frames(AFTERNOON/name/'fullspeed.mov',archive=True):
            work=raw.copy()
            n=lib.render4(addr(work),addr(m),addr(sites),len(sites),addr(buf),addr(bank),addr(metrics))
            assert n>=0 and np.all(metrics.sum(axis=(1,2))==W*H),(fid,n)
            totals+=metrics
            seq.append(fid);key.add(hashlib.sha256(m.tobytes()).hexdigest());fix+=n
            for f,p in zip(files,buf):p.tofile(f)
            if len(seq)%30==0:print(name,len(seq),flush=True)
    finally:
        for f in files:f.close()
    prev=json.loads((out.parent/'rec709/render.json').read_text())['scenes'][name]
    assert len(seq)==90 and seq[0]==prev['first'] and seq[-1]==prev['last']
    assert key=={prev['metadata']} and fix==prev['repairs']
    r=dict(source=name,indices=[seq[0],seq[-1]],decoder=sha(DEC),source_index=sha(AFTERNOON/name/'fullspeed.json'),
        metadata=key.pop(),repairs=fix,source_packets_checked=90,bank=sha(SCR/'tone.f32'),impl=sha(SCR/'build.c'),
        groups=['D2_linear_Y_le_0.18','other_peak_le_0.20','remaining_under_1','peak_ge_1'],
        y10_drop=[ [{str(j):int(v) for j,v in enumerate(h) if v} for h in a]for a in totals])
    (out/(name+'.json')).write_text(json.dumps(r,indent=1))
if __name__=='__main__':
    if sys.argv[1]=='build':build()
    else:clip(sys.argv[1])
