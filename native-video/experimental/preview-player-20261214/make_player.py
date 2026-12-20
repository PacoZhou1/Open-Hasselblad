"""Independent playback candidate derived from the verified buffer10 reader.
No serial, USB, device staging, settings or boot changes."""
from pathlib import Path
import sys,json,os,shutil,hashlib,subprocess,re
HERE=Path(__file__).resolve().parent
Q=HERE.parent/'quality-20261214'
ROOT=HERE.parents[2]
sys.path.insert(0,str(Q))
from playback import one,app,c,OUT as QUALITY
BASE=QUALITY/'buffer10'
OUT=ROOT/'local-verification/remaining-20261214/play/pool'
SRC=OUT/'src'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def patch(s):
    s=one(s,'struct player {','#include "workers.h"\nstruct player {')
    s=one(s,'    pthread_t reader, writer;', '''    struct x2v_worker reader,writer,draw[7];
    struct prr_dec_meta rendering_meta;
    int rendering_valid;''')
    a=s.index('static void render('); b=s.index('static void *read_fn',a)
    s=s[:a]+'''static void render(struct player *p)
{
    const struct prr_view *v=&p->view;
    struct render_job j[8];
    int n=p->threads<1?1:p->threads>8?8:p->threads;
    for(int i=0;i<n;i++){
        j[i]=(struct render_job){v,p->dec.fva,p->dec.stride,p->rgb,v->out_h*i/n,v->out_h*(i+1)/n};
        if(i)x2v_worker_run(&p->draw[i-1],render_job_fn,&j[i]);
    }
    render_job_fn(&j[0]);
    for(int i=1;i<n;i++)x2v_worker_wait(&p->draw[i-1]);
}

'''+s[b:]
    for slot,fn,flag in [('reader','read_fn','reading'),('writer','write_fn','writing')]:
        s=one(s,f'''    if (pthread_create(&p->{slot}, NULL, {fn}, p))
        {fn}(p);
    else
        p->{flag} = 1;''',f'''    x2v_worker_run(&p->{slot},{fn},p);
    p->{flag}=1;''')
        s=one(s,f'pthread_join(p->{slot}, NULL);',f'x2v_worker_wait(&p->{slot});')
    s=one(s,'''    join_read(p);
    join_write(p);
    p->ahead_idx = -1;''','''    join_read(p);
    join_write(p);
    x2v_worker_close(&p->reader);
    x2v_worker_close(&p->writer);
    for(int i=0;i<7;i++)x2v_worker_close(&p->draw[i]);
    p->rendering_valid=0;
    p->ahead_idx = -1;''')
    s=one(s,'    render(&p->view, p->dec.fva, p->dec.stride, p->rgb, p->threads);','    render(p);')
    # A per-clip cache with exact metadata. A WB/gain change must remain
    # visible immediately, even in frame-by-frame scrubbing.
    s=one(s,'    prr_view_setup(&p->view, &meta, p->dec.width, p->dec.height, p->scale, 0);','''    if (!p->rendering_valid ||
        memcmp(&p->rendering_meta,&meta,sizeof meta) ||
        p->view.scale!=p->scale ||
        p->view.out_w!=p->dec.width/p->view.scale ||
        p->view.out_h!=p->dec.height/p->view.scale) {
        prr_view_setup(&p->view, &meta, p->dec.width, p->dec.height, p->scale, 0);
        p->rendering_meta=meta;
        p->rendering_valid=1;
    }''')
    s=one(s,'static void apply_cmd(', (HERE/'seek.inc').read_text()+'\nstatic void apply_cmd(')
    s=one(s,'    if (!strcmp(op, "open") && src[0])',r'''    if (!strcmp(op,"seek")) {
        s+=n; skip_ws(&s);
        char expected[MAX_SRC];
        int used=0;
        while(s[used] && s[used]!='\n' && s[used]!='\r'){
            if(used>=MAX_SRC-1)return;
            expected[used]=s[used];used++;
        }
        expected[used]=0;
        seek_ms(p,src,expected);
        return;
    }
    if (!strcmp(op, "open") && src[0])''')
    return one(s,r'\"generation\":%d,',r'\"seekable\":true,\"generation\":%d,')

def build():
    j=json.loads((BASE/'receipt.json').read_text())
    assert sha(BASE/'x2v_prr_play')==j['sha256'] and j['sha256'].startswith('a313b1815a83')
    OUT.mkdir(parents=True,exist_ok=True)
    shutil.copytree(BASE/'src',SRC,dirs_exist_ok=True)
    for k,h in j['sources'].items():assert sha(SRC/k)==h
    p=SRC/'prr_play.c'
    p.write_text(patch(p.read_text()))
    shutil.copyfile(HERE/'workers.h',SRC/'workers.h')
    for name in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[name]=str(c.OUT/name.lower())
    app.P,app.B=SRC,OUT
    app.built.clear()
    overlay=json.loads((c.OUT/'player/receipt.json').read_text())
    assert j['base_sha256']==overlay['sha256']
    result=app.build('x2v_prr_play',[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c'],[],overlay['flags'])
    assert result['needed']==j['needed'] and result['exports']==j['exports']
    new=set(result['imports'])-set(j['imports'])
    assert all(k.startswith(('pthread_cond_','pthread_mutex_')) or k=='memcmp' for k in new),new
    result.update(parent_sha256=j['sha256'],host_build_only=True,additional_imports=sorted(new),pair=True,cached=False)
    (OUT/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['sha256'][:12],result['bytes'],sorted(new))
if __name__=='__main__':build()
