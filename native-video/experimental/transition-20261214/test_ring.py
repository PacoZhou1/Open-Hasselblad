"""Extract the actual three PRR write routines. No USB, no deploy."""
from pathlib import Path
import hashlib, json, subprocess, tempfile
HERE=Path(__file__).resolve().parent
B=HERE.parents[2]/'local-verification/remaining-20261214'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def parent(fps):
    d=(B/('integrated' if fps==30 else 'transition/sliced'))/str(fps)
    receipt=json.loads((d/'receipt.json').read_text())
    assert sha(d/'resident.c')==receipt['source' if fps==30 else 'resident']
    assert sha(d/f'quality{fps}.so')==receipt['sha256' if fps==30 else 'sha']
    return d
def extract(d):
    s=(d/'resident.c').read_text()
    def section(a,b):
        x=s.index(a)
        return s[x:s.index(b,x)]
    return section('static void ring_put(','static void *harvest_thread')+section('static int ring_write(','/* Under S.mu:')
STUB=r"""
#include <unistd.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static int calls,locks,fail_lock,fail_alloc;
static int allocate(void **p,size_t align,size_t n){
    ++calls; assert(align==4096);
    if(fail_alloc==2 || (fail_alloc==1 && n==(64u<<20)))return ENOMEM;
    return posix_memalign(p,align,n);
}
static int pin(const void *p,size_t n){
    ++locks;assert(p);return (fail_lock==2 || (fail_lock==1 && n==(64u<<20))) ? -1 : 0;
}
#define RING_INFO "meminfo"
#define posix_memalign allocate
#define mlock pin
#include "ring.inc"
struct {uint8_t *ring;} S;
static size_t consumed,writes;
static uint64_t base;
static int fault;
static uint8_t reference[132207];
static ssize_t mock_write(int fd,const void *p,size_t n,off_t pos){
    ++writes;
    assert(fd==7 && (uint64_t)pos==base+consumed && n>0);
    if(fault==1){errno=ENOSPC;return -1;}
    if(fault==2)return 0;
    if(writes%7==1){errno=EINTR;return -1;}
    size_t k=n<7137?n:7137;
    assert(consumed+k<=sizeof reference && !memcmp(reference+consumed,p,k));
    consumed+=k;return (ssize_t)k;
}
#define pwrite mock_write
"""
MAIN=r"""
static unsigned cases;
static void check(const char *info,int opt,int fa,int fl,int cap,int nc,int nl){
    cases++;
    remove(RING_INFO);
    if(info){
        FILE *f=fopen(RING_INFO,"w");assert(f);
        fputs("MemTotal: 937312 kB\n",f);fputs(info,f);fclose(f);
    }
    calls=locks=0;fail_alloc=fa;fail_lock=fl;
    assert(!S.ring);
    int rc=allocate_ring(&S.ring,opt);
    assert(calls==nc&&locks==nl);
    if(!cap){assert(rc==ENOMEM&&!S.ring);return;}
    assert(!rc&&S.ring && RING_BYTES==((size_t)cap<<20));
    uint8_t *old=S.ring;
    assert(!allocate_ring(&S.ring,!opt)&&old==S.ring&&calls==nc&&locks==nl);
    const uint64_t starts[]={0,1,RING_BYTES-1,RING_BYTES-4096,RING_BYTES-130000,
        (1ull<<32)-313,(1ull<<32)+RING_BYTES-98391,(1ull<<34)+19};
    for(unsigned i=0;i<sizeof starts/sizeof starts[0];i++){
        base=starts[i];
        size_t split=17311+i*5;
        for(size_t k=0;k<sizeof reference;k++)reference[k]=(k*177u+k/271u+i*43u)%253;
        ring_put(base,reference,split);
        ring_put(base+split,reference+split,sizeof reference-split);
        consumed=writes=0;fault=0;
        assert(!ring_write(7,base,base)&&!writes);
        assert(!ring_write(7,base,base+sizeof reference));
        assert(consumed==sizeof reference&&writes>2);
        consumed=writes=0;fault=1;
        assert(ring_write(7,base,base+sizeof reference)<0&&errno==ENOSPC&&!consumed);
        fault=2;
        assert(ring_write(7,base,base+sizeof reference)<0&&errno==EIO&&!consumed);
    }
    free(S.ring);S.ring=NULL;
}
int main(void){
    const char *ok="MemAvailable: 327680 kB\n";
    assert(allocate_ring(NULL,0)==EINVAL);
    check(ok,0,0,0,32,1,1); /* remains OFF even with room */
    check(NULL,1,0,0,32,1,1);
    check("MemAvailable: 327679 kB\n",1,0,0,32,1,1);
    check("MemAvailable: 400000 B\n",1,0,0,32,1,1);
    check("MemAvailable: 4294967296 kB\n",1,0,0,32,1,1);
    check(ok,1,1,0,32,2,1);
    check(ok,1,0,1,32,2,2);
    check(ok,1,0,2,32,2,2);
    check(ok,1,2,0,0,2,0);
    check(ok,1,0,0,64,1,1);
    printf("policies=%u offsets=8 pin/alloc fallback, wrap, EINTR, short, EIO, ENOSPC: PASS\n",cases);
    return 0;
}
"""
def run():
    sources={fps:extract(parent(fps)) for fps in (24,25,30)}
    assert len(set(sources.values()))==1
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        (p/'test.c').write_text(STUB+sources[30]+MAIN)
        subprocess.run(['clang','-std=gnu11','-Wall','-Wextra','-Werror','-O1','-g',
            '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',HERE,
            'test.c','-o','check'],check=True,cwd=td)
        result=subprocess.check_output(['./check'],cwd=td,text=True).strip()
        out=dict(stage='offline ASan+UBSan; no real writes or device allocation',
            sources={fps:sha(parent(fps)/'resident.c') for fps in sources},
            shared_routines=hashlib.sha256(sources[30].encode()).hexdigest(),
            policy=sha(HERE/'ring.inc'),checks=result)
        (HERE/'ring-test.json').write_text(json.dumps(out,indent=2)+'\n')
        print(result)
if __name__=='__main__':run()
