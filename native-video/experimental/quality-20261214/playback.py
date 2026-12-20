"""Offline-only branches on the pinned 14a playback source. No recording path changes."""
from pathlib import Path
import json,os,sys,shutil
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'dr-curve-20261214'))
import candidate as c
import build as app
BASE=c.OUT/'player'
OUT=c.ROOT/'local-verification/quality-20261214'
PIN='f5d85c6bea6078256c1ed9140807de9022c06912ef71eda0d174227d71b5bca1'
def one(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
def dec(src,pair,cache):
    decl=src/'prr_dec.h'
    d=src/'prr_dec.c'
    s=d.read_text()
    if pair:
        decl.write_text(one(decl.read_text(),'    uint8_t *sva;', '''    uint8_t *sva;
    void *spare;
    uint8_t *spare_va;'''))
        s=one(s,'    prr_putp(d->stream, PRR_STREAM_HANDLE, d->sbuf);','''    /* Do not compete for space with the first decoded surface. */
    prr_putp(d->stream, PRR_STREAM_HANDLE, d->sbuf);''')
        s=one(s,'    if (d->sbuf)\n','''    if (d->spare) duss_hal_mem_free(d->spare);
    if (d->sbuf)
''')
        s=one(s,'    if (meta) {','''    if (!d->tried_spare && d->stream_cap<=(12u<<20)) {
        void *next=NULL,*addr=NULL;
        d->tried_spare=1;
        if(!alloc_map(d,&next,&addr,d->stream_cap, 0) && next && addr &&
           next!=d->sbuf && addr!=d->sva){
            d->spare=next;d->spare_va=addr;
        }else if(next && next!=d->sbuf)duss_hal_mem_free(next);
    }
    if (meta) {''')
        decl.write_text(one(decl.read_text(),'    void *spare;','    int tried_spare;\n    void *spare;'))
    if cache:
        assert s.count('d->stream_cap, 0)')==1+pair
        s=s.replace('d->stream_cap, 0)','d->stream_cap, PRR_MEM_CACHED)')
        s=one(s,'    int rc = duss_hal_msdec_parse_header(d->dev, hdr);','''    int rc=duss_hal_mem_sync(d->sbuf,2);
    if(rc)return rc;
    rc = duss_hal_msdec_parse_header(d->dev, hdr);''')
    s=one(s,'        d->sync_rc = duss_hal_mem_sync(d->fbuf, d->sync_dir);','''        d->sync_rc = duss_hal_mem_sync(d->fbuf, d->sync_dir);
    if(d->sync_rc)return d->sync_rc;''')
    d.write_text(s)

def play(src):
    f=src/'prr_play.c'
    s=f.read_text()
    s=one(s,'(uint32_t)p->ahead_idx, prr_dec_input(&p->dec),',
          '(uint32_t)p->ahead_idx, p->dec.spare_va ? p->dec.spare_va : prr_dec_input(&p->dec),')
    a=s.index('    /* The decoder owns one compressed buffer.')
    b=s.index('    prr_view_setup(',a)
    plan=s[s.index('    int ahead =',a):b].replace('t2 - next_due','when - next_due')
    s=s[:a]+'''    if(!overlap) read_next(p,idx,t2);
'''+s[b:]
    sig='static int decode_index(struct player *p, int idx)'
    s=one(s,sig,'''static void read_next(struct player *p,int idx,double when)
{
'''+plan+'}\n\n'+sig)
    s=one(s,'        len = p->ahead_len;', '''        len = p->ahead_len;
        /* Only the playback owner swaps handles, and only after reader join. */
        struct prr_dec *d=&p->dec;
        if(d->spare && len>0) {
            void *handle=d->sbuf; uint8_t *ptr=d->sva;
            d->sbuf=d->spare;d->sva=d->spare_va;
            d->spare=handle;d->spare_va=ptr;
            prr_putp(d->stream,PRR_STREAM_HANDLE,d->sbuf);
        }''')
    s=one(s,'    if (len < 0 || prr_dec_decode', '''    int overlap=p->dec.spare!=NULL && len>0;
    if(overlap)read_next(p,idx,t1);
    if (len < 0 || prr_dec_decode''')
    f.write_text(s)

def make(pair,cache):
    info=json.loads((BASE/'receipt.json').read_text())
    target='x2v_prr_play'
    assert info['sha256']==PIN==c.h((BASE/target).read_bytes())
    folder=OUT/('buffer'+str(int(pair))+str(int(cache)))
    src=folder/'src'
    shutil.copytree(BASE/'src',src,dirs_exist_ok=True)
    for f,key in info['sources'].items():
        assert c.h((src/f).read_bytes())==key
    dec(src,pair,cache)
    if pair:play(src)
    for name in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[name]=str(c.OUT/name.lower())
    app.P,app.B=src,folder
    app.built.clear()
    out=app.build(target,[*app.TARGETS[target],'oem_spotmap.c'],[],info['flags'])
    for k in ['needed','imports','exports']:assert out[k]==info[k],k
    out.update(base_sha256=PIN, pair=pair, cached=cache, host_build_only=True)
    (folder/'receipt.json').write_text(json.dumps(out,indent=2))
    print(folder.name,out['sha256'][:14])
if __name__=='__main__':
    for choice in [(True,False),(False,True),(True,True)]:
        make(*choice)
