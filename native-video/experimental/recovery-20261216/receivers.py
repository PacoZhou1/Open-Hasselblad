"""Build RAW stats changes next to Z8, never over an installed parent."""
import os,sys,json,subprocess,shutil,hashlib
from switch import HERE,one
import levels
N=HERE.parent/'next-20261215'
ROOT=HERE.parents[2]
L=ROOT/'local-verification'
O=L/'recovery-20261216/receivers'
D=L/'next-20261215'
FUS=HERE.parent/'30fps-fix-20261117h/histogram/fused-prototype-i/resident-integration'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
def daily():
    sys.path.insert(0,str(N))
    import daily_sites as base
    from compile_traces import compile_one,elf_abi
    checked=read(D/'20261215z8/release/manifest.json')
    for fps in (24,25,30):
        d=O/str(fps);d.mkdir(exist_ok=True,parents=True)
        src=D/'daily/progressive'/str(fps)
        lib=f'quality{fps}.so'
        assert sha(src/lib)==checked['runtime'][f'/system/lib64/libx2v_quality{fps}_20261215z8.so']
        assert sha(src/'resident.c')==read(src/'evidence.json')['source']
        for f in src.glob('*.h'):shutil.copyfile(f,d/f.name)
        new=levels.publish((FUS/'runtime/tools_raw_runtime.inc').read_text())
        (d/'raw_levels.inc').write_text(new)
        def adapt(s):
            return one((src/'resident.c').read_text(),'#include "../tools_raw_runtime.inc"','#include "raw_levels.inc"')
        doc=compile_one(d,fps,adapt,base.PAL/'t',('ferror','fgetc','unsetenv'))
        assert elf_abi(src/lib)==elf_abi(d/lib)
        save(d/'receipt.json',dict(doc,baseline=sha(src/lib),publisher=sha(d/'raw_levels.inc')))
        print(fps,doc['product'],flush=True)
def setup():
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(L/'dr-curve-20261214'/k.lower())
if __name__=='__main__' and sys.argv[1:]==['daily']:
    setup();daily()

def fifty(delta=False,aligned=False,slot_ms=16):
    sys.path.insert(0,str(N))
    from long_build import elf_abi,rec,FIR,old
    assert not (delta and aligned)
    assert slot_ms==16 or (slot_ms==32 and aligned and not delta)
    d=O/('50-wait32' if slot_ms==32 else '50-delta' if delta else '50-aligned' if aligned else '50-budget');d.mkdir(exist_ok=True,parents=True)
    src=D/'g50/quality5-progressive-map'
    doc=read(src/'receipt.json')
    base=D/'g50/candidates/combined'
    filters=old/'g50colour'
    assert sha(src/'resident.c')==doc['source'] and sha(src/'g50.so')==doc['binary']
    assert sha(base/'g50.so')==doc['parent'] and sha(src/'view.conf')==doc['config']
    for f in src.glob('*.h'):shutil.copyfile(f,d/f.name)
    shutil.copyfile(src/'view.conf',d/'view.conf')
    (d/'g50_raw.inc').write_text(levels.publish((filters/'g50_raw.inc').read_text()))
    orig=(src/'resident.c').read_text()
    assert '#include "g50_raw.inc"'in orig
    # Preserve the measured ISO for the calibration sites, but keep the same
    # unfiltered source in both row output and sparse neighbour evaluation.
    nr=(base/'fused_nr.h').read_text()
    nr=one(nr,'static struct x2v_nr x2v_frame_nr;', 'static struct x2v_nr x2v_frame_nr;\nstatic unsigned site_iso;')
    nr=one(nr,'    if(iso){','    site_iso=x2v_frame_nr.iso;\n    x2v_frame_nr.iso=0;\n    if(iso){')
    nr=one(nr,'X2V_QUALITY v14 hf=still2','X2V_QUALITY v16 policy=g50_no_nr_dpc')
    (d/'fused_nr.h').write_text(nr)
    header=d/'input_dpc.h'
    header.write_text(one(header.read_text(),',x2v_frame_nr.iso);',',site_iso);'))
    ring=(HERE.parent/'transition-20261214/ring.inc').read_text()
    ring=one(ring,'#define LARGE_RING (64u<<20)','#define LARGE_RING (80u<<20)')
    ring=one(ring,'return kb>=320u*1024 && kb<1024u*1024;', '''/* Budget locked pages once, after encoder creation, before starting
       threads. Keep at least 192 MiB of the observed headroom for system,
       viewfinder, subject recognition and file service. */
    if(kb>=1024u*1024)return 0;
    if(kb>=(192u+80)*1024)return LARGE_RING;
    if(kb>=(192u+64)*1024)return (64u<<20);
    if(kb>=(192u+48)*1024)return (48u<<20);
    return 0;''')
    first=ring.index('    if(large && ring_headroom()')
    last=ring.index('    if(posix_memalign(&v,4096,DEFAULT_RING))',first)
    ring=ring[:first]+'''    size_t n=large?(size_t)ring_headroom():0;
    for(;n>DEFAULT_RING;n-=(16u<<20)) {
        if(posix_memalign(&v,4096,n))continue;
        if(!mlock(v,n)) {
            *out=v;active_ring_bytes=n;
            return 0;
        }
        free(v);v=NULL;
    }
'''+ring[last:]
    (d/'ring.inc').write_text(ring)
    orig=one(orig,'#define RING_BYTES (32u << 20)','#include "ring.inc"')
    # Return capacity as each aligned slice finishes, even during final drain.
    # Frames spanning a slice are still retired only after the complete frame.
    orig=one(orig,'        S.writer_busy = 1;', '''        const uint64_t burst = 8u << 20;
        if (to - from > burst) to = from + burst;
        S.writer_busy = 1;''')
    start=orig.index('        if (!e && !S.ring && posix_memalign(')
    end=orig.index('        if (!e) e = pthread_create(&th, NULL, harvest_thread',start)
    assert 'mlock(S.ring, RING_BYTES)' in orig[start:end]
    orig=orig[:start]+'''        if(!e) {
            e=allocate_ring(&S.ring,1);
            fprintf(stderr,"X2V_RING bytes=%zu rc=%d\\n",e?(size_t)0:active_ring_bytes,e);
        }
'''+orig[end:]
    orig=one(orig,'geom.dst_stride_px * 2, 0, 0, 4, 3, 0, 1, 10u << 20','geom.dst_stride_px * 2, 0, 0, 5, 5, 0, 1, 10u << 20')
    if delta:
        import check_residual
        data=check_residual.body()
        assert read(O.parent/'delta.json')['sha']==hashlib.sha256(data.encode()).hexdigest()
        (d/'delta_rows.h').write_text(data)
        orig=one(orig,'#include "centered.h"','#include "delta_rows.h"')
        orig=one(orig,'else mid_rows(&fused_pre_ops,','else delta_rows(&fused_pre_ops,')
    if aligned:
        sys.path.insert(0,str(HERE/'audit-af/queue'))
        import prefix
        assert orig==(O/'50-budget/resident.c').read_text()
        orig=prefix.change(orig)
        assert 'g50q.bin' not in orig
    (d/'resident.c').write_text(orig)
    commands=read(old/'g50triplet/receipt.json')['commands']
    if slot_ms==32:
        # D1 lost callback #23 on the sole 16 ms input-slot deadline.
        # Wait on the original predicate with enc.mu released; never loop
        # for a fresh timeout or hold an encoder slot past its lifetime.
        prior=(old/'g50triplet/slot_wait.h').read_text()
        assert prior==(HERE.parent/'30fps-slot-wait-20261117m/slot_wait.h').read_text().replace(
                    'tv_nsec+=2000000L','tv_nsec+=16000000L').replace('exceed 2ms','exceed 16ms')
        (d/'slot_wait.h').write_text(one(prior,'tv_nsec+=16000000L','tv_nsec+=32000000L').replace('exceed 16ms','exceed 32ms'))
        assert (O/'50-aligned/resident.c').read_bytes()==(d/'resident.c').read_bytes()
    cc,ld=commands[-2:]
    if delta:
        assert 'asimdrdm' in (L/'platform-live-20261012.json').read_text()
        cc[cc.index('-mtune=cortex_a55')]='-mcpu=cortex_a55'
    idx=cc.index('-I')
    cc[idx:idx]=['-I',str(base),'-I',str(filters),'-I',str(N),'-I',str(rec/'t'),'-I',str(FIR)]
    ld[ld.index(cc[-1])]=str(d/'resident.o')
    ld[ld.index(commands[2][-1])]=str(base/'prr_enc.o')
    cc[-3]=str(d/'resident.c');cc[-1]=str(d/'resident.o')
    ld[-1]=str(d/'g50.so')
    for cmd in (cc,ld):
        assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
        subprocess.run(cmd,check=True,cwd=ROOT)
    assert elf_abi(src/'g50.so')==elf_abi(d/'g50.so')
    assert b'policy=g50_no_nr_dpc' in (d/'g50.so').read_bytes()
    save(d/'receipt.json',dict(doc,baseline=doc['binary'],binary=sha(d/'g50.so'),publisher=sha(d/'g50_raw.inc'),
        high=False,rb=0,mix=None,point_mix=None,source=sha(d/'resident.c'),input_slots=5,output_pairs=5,ring_mib=[32,48,64,80],reserve_mib=192,burst_mib=8,ring_sha=sha(d/'ring.inc'),dpc=sha(header),policy=sha(d/'fused_nr.h'),filter='off-50-only'))
    print(50,sha(d/'g50.so'),flush=True)
    if slot_ms==32:
        assert sha(d/'g50.so')!=sha(O/'50-aligned/g50.so')
        save(d/'receipt.json',dict(read(d/'receipt.json'),slot_ms=slot_ms,slot_sha=sha(d/'slot_wait.h')))
if __name__=='__main__' and sys.argv[1:]==['50']:
    setup();fifty()
if __name__=='__main__' and sys.argv[1:]==['delta']:
    setup();fifty(True)
if __name__=='__main__' and sys.argv[1:]==['aligned']:
    setup();fifty(aligned=True)
if __name__=='__main__' and sys.argv[1:]==['wait32']:
    setup();fifty(aligned=True,slot_ms=32)
