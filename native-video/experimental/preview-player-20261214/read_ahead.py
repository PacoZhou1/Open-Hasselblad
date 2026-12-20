"""A/B compressed-sample readahead, using the same player and image path."""
from make_player import HERE,ROOT,OUT,SRC,app,c,one,sha,os,sys,shutil,json
from pathlib import Path
import check as host

HINT='''    /* Ask for only the next sample. This is a hint, not an I/O
     * completion: every displayed sample still uses exact-length pread.
     * A late or unsupported hint must never change the returned data. */
#if defined(POSIX_FADV_WILLNEED)
    if (i+1 < r->count) {
        uint32_t next=i+1;
        uint64_t at=r->offsets[next], bytes=r->sizes[next];
        if (bytes && bytes<=cap && at<=r->file_size && bytes<=r->file_size-at)
            (void)posix_fadvise(r->fd,(off_t)at,(off_t)bytes,POSIX_FADV_WILLNEED);
    }
#elif defined(__APPLE__)
    if (i+1 < r->count) {
        struct radvisory hint={(off_t)r->offsets[i+1],(int)r->sizes[i+1]};
        (void)fcntl(r->fd,F_RDADVISE,&hint);
    }
#endif
'''

def compile_one(name='pool2'):
    assert name in ('pool2','pool3')
    root=OUT.parent/name
    assert not (root/'staged').exists()
    original=json.loads((OUT/'receipt.json').read_text())
    assert sha(OUT/'x2v_prr_play')==original['sha256']
    assert original['sha256'].startswith('e22ab9d83e6d')
    assert all(sha(SRC/k)==v for k,v in original['sources'].items())
    src=root/'src'
    shutil.copytree(SRC,src,dirs_exist_ok=True)
    f=src/'prr_movr.c'
    original_read=f.read_text()
    read='    uint8_t *p = buf;\n    uint32_t got = 0;'
    if name=='pool2':
        f.write_text(one(original_read,read,HINT+read))
        allowed={'posix_fadvise','posix_fadvise64'}
    else:
        header=src/'prr_movr.h'
        oldsig='int prr_movr_read(const struct prr_movr *r'
        newsig='int prr_movr_read(struct prr_movr *r'
        header.write_text(one(one(header.read_text(),oldsig,newsig),'    int fd;', '''    int fd;
    int dma_fd;
    uint32_t aligned_reads, buffered_reads;
    uint32_t dma_cap;
    void *dma;'''))
        marker='int prr_movr_open(struct prr_movr *r, const char *path)'
        s=one(original_read,marker,(HERE/'aligned_reader.inc').read_text()+'\n'+marker)
        end='    return 0;\n}\n\nint prr_movr_read'
        s=one(s,end,'    try_aligned_open(r,path,&st);\n'+end)
        s='#include <stdio.h>\n'+one(s,oldsig,newsig)
        s=one(s,read,'    if(read_aligned_sample(r,i,buf)){++r->aligned_reads;return (int)r->sizes[i];}\n    ++r->buffered_reads;\n'+read)
        s=one(s,'    if (r->fd >= 0)',r'''    if (r->dma) { close(r->dma_fd);free(r->dma); }
    if (r->aligned_reads || r->buffered_reads)
        fprintf(stderr,"X2V_READ aligned=%u buffered=%u\n",r->aligned_reads,r->buffered_reads);
    if (r->fd >= 0)''')
        f.write_text(s)
        allowed={'posix_memalign','fprintf'}
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):os.environ[k]=str(c.OUT/k.lower())
    app.P,app.B=src,root
    app.built.clear()
    flags=json.loads((c.OUT/'player/receipt.json').read_text())['flags']
    receipt=app.build('x2v_prr_play',[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c'],[],flags)
    assert receipt['exports']==original['exports'] and receipt['needed']==original['needed']
    fresh=set(receipt['imports'])-set(original['imports'])
    assert fresh<=allowed,fresh
    receipt.update(parent_sha256=original['sha256'],host_build_only=True,pair=True,cached=False)
    (root/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(name,receipt['sha256'][:16],fresh,flush=True)
    host.OUT=root;host.SRC=src
    host.probe('address,undefined')

if __name__=='__main__':compile_one(*sys.argv[1:])
