/* Optional, diagnostic G50 variant only. Include after body_map.h.
 * No coordinates embedded or learned from the current scene. The old gate
 * still applies to every factory candidate and outside deep shadows. */
#ifndef X2V_G50_SHADOW
#define X2V_G50_SHADOW
#include <string.h>
static uint32_t shadow_sites[X2V_EXTRA_LIMIT];
static unsigned shadow_count;
static int shadow_load(uint32_t *sites,size_t *count,const char *path){
    shadow_count=0;
    if(!path||!*count)return 0;
    FILE *f=fopen(path,"rb");
    if(!f)return 0;
    uint32_t data[10+X2V_EXTRA_LIMIT];
    size_t len=fread(data,1,sizeof data,f);
    int good=len>=44&&len%4==0&&fgetc(f)==EOF&&!ferror(f);
    if(fclose(f)||!good)return -1;
    int n=x2v_local_merge(sites,X2V_DPC_MAX_SITES,count,data,len/4);
    if(n>0){memcpy(shadow_sites,data+8,(size_t)n*4);shadow_count=(unsigned)n;}
    return n;
}
static inline int shadow_known(uint32_t site) {
    unsigned a=0,b=shadow_count;
    while(a<b) {
        unsigned i=(a+b)>>1;
        if(shadow_sites[i]<site)a=i+1;
        else b=i;
    }
    return a<shadow_count&&shadow_sites[a]==site;
}
static inline int shadow_accept(uint32_t site,unsigned value,unsigned neighbor,unsigned iso){
    if(value>=neighbor+X2V_DPC_EXCESS)return 1;
    return iso>=800 && iso<=409600 && neighbor<=1024 && value>=neighbor+1024 && shadow_known(site);
}
#endif
