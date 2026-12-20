"""Only change 30p PRR staging. Build next to a byte-for-byte rebuilt D2."""
from pathlib import Path
import hashlib,sys,json,os,subprocess,shutil,tarfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'monitor'))
from build import ROOT,OUT as MON,RELEASE,sha,abi,recipe,D2,PIN,verify_reference
from derive import once
OUT=MON.parent/'capture'/'a6'
BASE=RELEASE/'receivers/30'

def between(q,a,b):
    i=q.index(a)
    return q[i:q.index(b,i)]

def transform(q):
    # Reuse the deployed 50p header alignment and bounded writes. Only
    # the allocation policy and observability differ from that writer.
    g=RELEASE/'receivers/50-aligned/resident.c'
    assert sha(g)==json.loads(g.with_name('receipt.json').read_text())['source']
    r=g.read_text()
    q=once(q,'#define RING_BYTES (32u << 20)','#include "ring.inc"\n#include "stats.inc"')
    q=once(q,between(q,'        if (!e && !S.ring && posix_memalign','        if (!e) e = pthread_create(&th, NULL, harvest_thread'),
        between(r,'        if(!e) {\n            e=allocate_ring','        if (!e) e = pthread_create(&th, NULL, harvest_thread'))
    q=once(q,between(q,'        S.writer_busy = 1;','        if (e && direct)'),
        between(r,'        const uint64_t burst =','        if (e && direct)'))
    q=once(q,'        S.ring_out = to;\n        retire_frames(to, e);',
        '''        if(S.mov_open)pressure_write(t,now_ns(),from,to);
        S.ring_out = to;
        retire_frames(to, e);''')
    q=once(q,'    S.ring_in = m.pos;', '    pressure_reset();\n    S.ring_in = m.pos;')
    q=once(q,'        atomic_fetch_add(&S.seen, 1);\n        if (ok) x2v_diag_raw',
        '        unsigned ordinal=1+atomic_fetch_add(&S.seen, 1);\n        if (ok) x2v_diag_raw')
    for reason in ('ok?X2V_FE_NO_SOURCE_SLOT:X2V_FE_INVALID_SHAPE','X2V_FE_PREPARE_FAILED'):
        note='            x2v_fe_outcome(evidence,'+reason+');'
        q=once(q,note,note+'\n            if(S.mode==MODE_PRR)missed_callback(ordinal);')
    old=between(q,'        while (ok && S.mov_open && (S.ring_in','        ok = ok && S.mov_open;')
    assert old.endswith('            pthread_cond_wait(&S.cv, &S.mu);\n')
    q=once(q,old,'        uint64_t blocked=0;\n'+old.replace('))\n', ''')) {
            if(!blocked)blocked=now_ns();
''')+'''        }
        if(blocked && S.mov_open)pressure_block(blocked,now_ns());
''')
    q=once(q,'    char j[2048], st[192];','    char j[3072], st[192];')
    prefix=r'\"slot_wait_max_us\":%llu,'
    q=once(q,prefix,prefix+r'\"ring_bytes\":%zu,\"ring_waits\":%u,\"ring_wait_peak_us\":%llu,\"ring_wait_at_ms\":%u,\"slow_write_at_ms\":%u,\"slow_write_offset\":%llu,\"slow_write_bytes\":%u,\"first_drop_callback\":%u,\"last_drop_callback\":%u,')
    q=once(q,'(unsigned long long)atomic_load(&slot_wait.max_us), stall_json',
        '''(unsigned long long)atomic_load(&slot_wait.max_us),
        RING_BYTES,pressure.blocks,(unsigned long long)(pressure.block_ns/1000),
        offset_ms(S.clip_begin_ns,pressure.block_at_ns),offset_ms(S.clip_begin_ns,pressure.write_at_ns),
        (unsigned long long)pressure.write_offset,pressure.write_bytes,
        atomic_load(&first_miss),atomic_load(&last_miss), stall_json''')
    return q

def generate():
    assert sha(D2)==PIN
    parent=json.loads((BASE/'receipt.json').read_text())
    with tarfile.open(D2) as t:
        assert t.extractfile('payload/system/lib64/libx2v_quality30_20261216d2.so').read()==(BASE/'quality30.so').read_bytes()
    assert sha(BASE/'quality30.so')==parent['product'] and sha(BASE/'resident.c')==parent['source']
    return transform((BASE/'resident.c').read_text())

def compile_at(dst):
    dst.mkdir(exist_ok=True,parents=True)
    code=generate()
    for source in [*BASE.glob('*.h'), BASE/'raw_levels.inc',HERE/'ring.inc',HERE/'stats.inc']:
        shutil.copyfile(source,dst/source.name)
    (dst/'resident.c').write_text(code)
    cc,ld=recipe(30,dst)
    env={**os.environ,'TMPDIR':str(dst),'ZIG_LOCAL_CACHE_DIR':str(OUT/'cache-local'),
        'ZIG_GLOBAL_CACHE_DIR':str(OUT/'cache-global'),'CLANG_MODULE_CACHE_PATH':str(OUT/'cache-clang')}
    for cmd in (cc,ld):subprocess.run(cmd,cwd=ROOT,env=env,check=True)
    lib=dst/'quality30.so'
    x,y=abi(BASE/'quality30.so'),abi(lib)
    assert x[:2]==y[:2]
    added=sorted(y[2]-x[2])
    assert set(added)<={'strtoul','fgets','fopen','fclose','strncmp','strcmp','__fgets_chk'},added
    receipt=dict(baseline=PIN,reference=sha(BASE/'quality30.so'),library=sha(lib),
        source=sha(dst/'resident.c'),extraImports=added,policy=sha(dst/'ring.inc'),stats=sha(dst/'stats.inc'),
        profile=30,scope='offline candidate; no installed hardware claim',initialMiB=32,maxMiB=128,reserveMiB=160)
    assert '#define X2V_RESERVE_MIB 160u' in (dst/'ring.inc').read_text()
    (dst/'build.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(receipt)

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    verify_reference(BASE/'quality30.so',MON/'r30/quality30.so')
    compile_at(OUT/'stall30')
