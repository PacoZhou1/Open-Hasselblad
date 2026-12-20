/* PRR only. Called under enc_mu, before the consumer threads are created.
 * Once published the selected size cannot change, even across clip starts. */
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <sys/mman.h>
#include <stdint.h>
#include <string.h>
#define DEFAULT_RING (32u<<20)
#define LARGE_RING (64u<<20)
static size_t active_ring_bytes=DEFAULT_RING;
#define RING_BYTES active_ring_bytes
#ifndef RING_INFO
#define RING_INFO "/proc/meminfo"
#endif
static int ring_headroom(void) {
    FILE *f=fopen(RING_INFO,"r");
    if(!f)return 0;
    char line[160]; unsigned long kb=0;
    while(fgets(line,sizeof line,f)){
        const char *p=line;char *end;
        if(strncmp(p,"MemAvailable:",13))continue;
        p+=13;while(*p==' '||*p=='\t')p++;
        if(*p<'0'||*p>'9')break;
        kb=strtoul(p,&end,10);
        while(*end==' '||*end=='\t')end++;
        if(strcmp(end,"kB\n")&&strcmp(end,"kB"))kb=0;
        break;
    }
    fclose(f);
    return kb>=320u*1024 && kb<1024u*1024;
}
static int allocate_ring(uint8_t **out,int large) {
    if(!out)return EINVAL;
    if(*out)return 0;
    void *v=NULL;
    if(large && ring_headroom() && !posix_memalign(&v,4096,LARGE_RING)) {
        if(!mlock(v,LARGE_RING)) {
            *out=v;active_ring_bytes=LARGE_RING;
            return 0;
        }
        /* The test only admits a resident large ring. No retry every frame. */
        free(v);v=NULL;
    }
    if(posix_memalign(&v,4096,DEFAULT_RING))return ENOMEM;
    if(mlock(v,DEFAULT_RING))memset(v,0,DEFAULT_RING);
    active_ring_bytes=DEFAULT_RING;
    *out=v;return 0;
}
