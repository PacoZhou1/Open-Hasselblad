"""One alternate G50 encoder submission path. No new buffers, no boot entry."""
from build import ROOT,HERE,SNAP,one,sha,elf_abi
import os,json,tempfile,subprocess
from pathlib import Path
D=ROOT/'local-verification/remaining-20261214/g50triplet'
BASE=ROOT/'local-verification/full50-20261214/ticketicsdepnrtailfaira55exactrow'
GUARD=HERE/'ready_pair.inc'
def prepare():
    original=BASE/'prr_enc.c'
    assert sha(original)=='4e2ce035d3aa2a5f74ce1cf1b8862709014191bee658a5c78c0261e8e86d8f82'
    t=original.read_text()
    at=t.index('int prr_enc_submit(')
    start=t.index('    int irc=duss_hal_mem_sync(',at)
    end=t.index('    for (int k = 0; k < 2; k++)',start)
    t=t[:at]+GUARD.read_text()+'\n'+t[at:start]+'''    pthread_mutex_lock(&e->mu);
    int pair=ready_pair_locked(e);
    if(pair<0) {
        pthread_mutex_unlock(&e->mu);
        return -EAGAIN;
    }
    struct prr_stream_pair *p=&e->st[pair];
    p->busy=1;
    pthread_mutex_unlock(&e->mu);
    int irc=duss_hal_mem_sync(f->ibuf,1);
    pthread_mutex_lock(&e->mu);
    if(irc) {
        p->busy=0;
        f->busy=0;
        pthread_cond_broadcast(&e->cv);
        pthread_mutex_unlock(&e->mu);
        return -EIO;
    }
'''+t[end:]
    t=one(t,'    p->busy = 1;\n    p->done = 0;', '    p->done = 0;')
    t=one(t,'    int rc = duss_hal_msenc_encfrm(e->enc, k);',
          '    int rc = sync_rc ? -EIO : duss_hal_msenc_encfrm(e->enc, k);')
    return one(t,'        f->busy = 0;\n    } else {\n        e->submitted++;',
       '''        f->busy = 0;
        /* Hardware rejected this submission. Input ownership is gone;
         * do not let the retry loop take another frame's surface. */
        if (rc == -EAGAIN) rc = -EIO;
        pthread_cond_broadcast(&e->cv);
    } else {
        e->submitted++;''')
def test(tmp,t,sanitizer):
    code=t[t.index('static int ready_pair_locked('):t.index('int prr_enc_pending(')]
    (tmp/'submit.inc').write_text(code)
    exe=tmp/'test'
    subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O2',
        '-fsanitize='+sanitizer,'-fno-sanitize-recover=all','-I',tmp,
        '-I',SNAP/'prores-raw-encoder',HERE/'test_pair.c','-o',exe],check=True,cwd=tmp)
    return subprocess.check_output([exe],cwd=tmp,timeout=10,text=True).strip()
def build(tmp,t):
    recipe=json.loads((D/'receipt.json').read_text())
    assert recipe['sha256']==sha(D/'g50.so')=='0e182e3d4b0c173adee8e4b77138101bfd8fe997513ed91ec044536de001aa29'
    cc=recipe['commands'][2]
    ld=recipe['commands'][-1]
    for cmd in (cc,ld):assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    assert Path(cc[-3])==BASE/'prr_enc.c'
    src=tmp/'prr_enc.c';src.write_text(t)
    out=tmp/'pair50.so'
    ld[ld.index(cc[-1])]=str(tmp/'prr_enc.o')
    cc[-3]=str(src);cc[-1]=str(tmp/'prr_enc.o')
    ld[-1]=str(out)
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    for cmd in (cc,ld):subprocess.run(cmd,cwd=ROOT,check=True)
    assert elf_abi(out)==elf_abi(D/'g50.so')
    return dict(parent=recipe['sha256'],build=sha(out),source=sha(src),abi_match=True)
def main():
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td);t=prepare()
        result={'mode':'host mock of HAL; no device; G50 submission only; no other experimental changes'}
        for sanitizer in ('address,undefined','thread'):
            result[sanitizer]=test(tmp,t,sanitizer)
        result['compile']=build(tmp,t)
        print(result)
        (HERE/'pair-results.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
