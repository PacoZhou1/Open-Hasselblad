/* Projected 3888x2912 output. An optional, per-unit supplement, never a
 * replacement for factory data. Parse to completion before touching sites.
 * File format LE u32: magic,version,W,H,base_count,supp_count,base_hash[2],
 * then supp_count addresses and record hash[2]. No coordinate list in code. */
#ifndef X2V_BODY_MAP_H
#define X2V_BODY_MAP_H
#include "oem_spotmap.h"
#include <stdint.h>
#include <stdio.h>
enum { X2V_EXTRA_LIMIT=128 };
static inline uint64_t x2v_site_tag(const uint32_t *w, size_t n) {
    uint64_t h=UINT64_C(14695981039346656037);
    for(size_t k=0;k<n;++k) {h ^= w[k];h *= UINT64_C(1099511628211);}
    return h;
}
static inline int x2v_local_merge(uint32_t *sites,size_t cap,size_t *len,
                                  const uint32_t *a,size_t words) {
    if (!a || !sites || !len || !*len || *len>cap || cap>X2V_DPC_MAX_SITES ||
        words<11 || words>10+X2V_EXTRA_LIMIT || a[0]!=0x31564358u || a[1]!=1 ||
        a[2]!=X2V_DPC_W || a[3]!=X2V_DPC_H || a[4]!=*len || a[5]!=words-10 ||
        a[5]>cap-*len || x2v_site_tag(sites,*len)!=((uint64_t)a[7]<<32|a[6]) ||
        x2v_site_tag(a,words-2)!=((uint64_t)a[words-1]<<32|a[words-2]))return -1;
    const uint32_t *extra=a+8;
    size_t n=*len,m=a[5],pos=0;
    for(size_t i=0;i<m;i++){
        unsigned p=extra[i],x=p%X2V_DPC_W,y=p/X2V_DPC_W;
        if (x<2||x>=X2V_DPC_W-2||y<2||y>=X2V_DPC_H-2||
            ((x^y)&1u)||(i && extra[i-1]>=p))return -1;
        while(pos<n && sites[pos]<p)pos++;
        if(pos<n && sites[pos]==p)return -1;
    }
    *len=n+m;
    while(m){
        if(n && sites[n-1]>extra[m-1]){
            sites[n+m-1]=sites[n-1];n--;
        }else{
            sites[n+m-1]=extra[m-1];m--;
        }
    }
    return (int)a[5];
}
static inline int x2v_local_load(uint32_t *sites,size_t *count,const char *path){
    if(!path||!*count)return 0;
    FILE *file=fopen(path,"rb");
    if(!file)return 0;
    uint32_t data[10+X2V_EXTRA_LIMIT];
    int64_t total=fseeko(file,0,SEEK_END)==0 ? ftello(file) : -1;
    int ok=total>=44 && (uint64_t)total<=sizeof(data) && total%4==0 &&
           fseeko(file,0,SEEK_SET)==0 && fread(data,1,(size_t)total,file)==(size_t)total;
    fclose(file);
    return ok?x2v_local_merge(sites,X2V_DPC_MAX_SITES,count,data,(size_t)total/4):-1;
}
#endif
