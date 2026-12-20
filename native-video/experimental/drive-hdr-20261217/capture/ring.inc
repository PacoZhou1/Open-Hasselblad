/* Chosen once, before the first encoder output. No reclaim or resizing in
 * the sensor callback. Keep the previous 32 MiB allocation as last resort. */
#include <sys/mman.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#define DEFAULT_RING (32u<<20)
#define LARGE_RING (128u<<20)
/* With AF-C + people the body reports ~300 MiB before the first clip.
 * Keep at least 160 MiB in the growth budget (including reclaimable pages).
 * A5 kept 208 and selected only 80 MiB, blocking on a 424 ms write. */
#define X2V_RESERVE_MIB 160u
#ifndef RING_INFO
#define RING_INFO "/proc/meminfo"
#endif
static size_t active_ring_bytes=DEFAULT_RING;
#define RING_BYTES active_ring_bytes
static size_t ring_budget(void) {
    FILE *f=fopen(RING_INFO,"r");
    if(!f)return DEFAULT_RING;
    char line[160]; unsigned long kb=0;
    while(fgets(line,sizeof line,f)){
        if(strncmp(line,"MemAvailable:",13))continue;
        char *p=line+13,*end;
        while(*p==' '||*p=='\t')p++;
        if(*p<'0'||*p>'9')break;
        kb=strtoul(p,&end,10);
        while(*end==' '||*end=='\t')end++;
        if(strcmp(end,"kB\n")&&strcmp(end,"kB"))kb=0;
        break;
    }
    fclose(f);
    if(kb>=1024u*1024 || kb<(X2V_RESERVE_MIB+48)*1024)return DEFAULT_RING;
    size_t mb=((size_t)kb/1024-X2V_RESERVE_MIB)&~(size_t)15;
    return mb>=128?LARGE_RING:(mb<<20);
}
static int allocate_ring(uint8_t **out,int large) {
    if(!out)return EINVAL;
    if(*out)return 0;
    size_t n=large?ring_budget():DEFAULT_RING;
    for(;;n-=(16u<<20)){
        void *mem=NULL;
        if(!posix_memalign(&mem,4096,n)){
            int pinned=mlock(mem,n)==0;
            if(pinned || n==DEFAULT_RING){
                if(!pinned)memset(mem,0,n);
                *out=mem;active_ring_bytes=n;
                return 0;
            }
            free(mem);
        }
        if(n==DEFAULT_RING)return ENOMEM;
    }
}
