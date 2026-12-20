"""Measure true encoder preparation, isolated from the permanent release."""
import hashlib,json,os,re,subprocess,sys
from pathlib import Path
from init_rates import ROOT,HERE,B,TRIAL,sha,read,one,elf_abi
WORK=B/'transition/prepared'
def patch_resident(code):
    # Reuse the controller (no second hardware owner). Sticky failure avoids
    # re-creating workers if the second pthread_create has failed.
    return one(code,'int pe = 0; /* AF idle trial: encoder opens on actual record. */',
        '''int pe = 0;
                    if (!strcmp(arg,"prores_raw") && !arg2[0] && !atomic_load(&released)) {
                        uint64_t started=now_ns();
                        pe=ensure_encoder();
                        fprintf(stderr,"X2V_PREP elapsed_us=%llu result=%d ready=%d\\n",
                            (unsigned long long)((now_ns()-started)/1000),pe,atomic_load(&enc_ready));
                        if(pe) { S.error=pe; atomic_store(&S.state,ST_ERROR); }
                    }''')

def build(fps):
    assert fps in (24,25,30)
    work=WORK/str(fps)
    work.mkdir(exist_ok=True,parents=True)
    assert not (work/'staged').exists()
    base=B/'integrated'/str(fps)
    info=read(base/'receipt.json')
    src=base/'resident.c'
    assert sha(src)==info['source']
    obj=f'quality{fps}.so'
    assert sha(base/obj)==info['sha256']
    cc,ld=[c[:] for c in info['commands']]
    for cmd in [cc,ld]:
        assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    assert Path(cc[-3])==src and Path(cc[-1])==base/'resident.o'
    original=base/obj
    if fps!=30:
        guard=TRIAL/str(fps)
        assert read(guard/'receipt.json')['parent']==sha(original)
        original=guard/obj
        assert read(guard/'receipt.json')['sha256']==sha(original)
        idx=next(i for i,x in enumerate(ld) if x.endswith('16-fps_guard_session.c.o'))
        ld[idx]=str(guard/'guard.o')
    (work/'resident.c').write_text(patch_resident(src.read_text()))
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    ld[ld.index(cc[-1])]=str(work/'resident.o')
    cc[-3]=str(work/'resident.c')
    cc[-1]=str(work/'resident.o')
    ld[-1]=str(work/obj)
    subprocess.run(cc,cwd=ROOT,check=True)
    subprocess.run(ld,cwd=ROOT,check=True)
    assert elf_abi(work/obj)==elf_abi(original)
    receipt={'fps':fps,'parent_sha':sha(original),'sha256':sha(work/obj),
             'source':sha(work/'resident.c'),'abi_same':True}
    (work/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(receipt)

def apply(payload,runtime,dest,fps):
    assert fps==30
    work=WORK/str(fps)
    cert=read(work/'receipt.json')
    src=work/f'quality{fps}.so'
    assert sha(src)==cert['sha256']
    old='/system/lib64/libx2v_quality30_20261214j.so'
    new='/system/lib64/libx2v_prepare30_20261215.so'
    session=payload['session.sh'].decode()
    session=one(one(session,old,new),cert['parent_sha'],cert['sha256'])
    session=one(session,r"""    printf '1\n' > "$LIVE/seq" &&
        printf '1 prep\n' > "$LIVE/command.tmp" &&""",
        r'''    ep_prep="1 prep"
    if [ "$FPS" = 30 ] && [ "${X2V_ENTER_CODEC:-}" = prores_raw ]; then
        ep_prep="1 prep prores_raw"
    fi
    printf '1\n' > "$LIVE/seq" &&
        printf '%s\n' "$ep_prep" > "$LIVE/command.tmp" &&''')
    session=one(session,'    log s9_prep_ack',r'''    if [ "$ep_prep" = "1 prep prores_raw" ]; then
        case "$ep_json" in *'"encoder_ready":1,'*) log s9_encoder_confirmed;; *) return 1;; esac
    fi
    log s9_prep_ack''')
    sup=payload['supervisor.sh'].decode()
    sup=one(sup,'X2V_FPS=$FPS X2V_GUI_MODE=overlay sh "$SESSION" "$1"',
        'X2V_FPS=$FPS X2V_ENTER_CODEC=$CODEC X2V_GUI_MODE=overlay sh "$SESSION" "$1"')
    slot=(B/'trial/module-slot.sh').read_text()
    for k,v in [('D',dest),('src',dest+'/prepared.so'),('new',new),('hex',sha(src))]:
        slot,n=re.subn('(?m)^'+k+'=.*$',k+'='+v,slot)
        assert n==1
    payload['slot.sh']=slot.encode()
    payload['session.sh']=session.encode()
    payload['supervisor.sh']=sup.encode()
    payload['prepared.so']=src.read_bytes()
    runtime[dest+'/session.sh']=hashlib.sha256(payload['session.sh']).hexdigest()
    runtime[new]=cert['sha256']

if __name__=='__main__':build(int(sys.argv[1]))
