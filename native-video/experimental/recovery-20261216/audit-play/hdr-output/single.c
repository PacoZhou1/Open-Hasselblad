#include "hdr_frame.h"
#include "oem_spotmap.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef X2V_ANDROID
#include "prr_movr.h"
#endif

static int number(const char *s,unsigned limit,unsigned *out) {
    if(!s || !s[0] || (s[0]=='0' && s[1]))return -1;
    unsigned n=0;
    while(*s) {
        if(*s<'0' || *s>'9' || n>limit/10u)return -1;
        n=n*10u+(unsigned)(*s++-'0');
        if(n>limit)return -1;
    }
    *out=n;return 0;
}

#ifndef X2V_ANDROID
/* The host harness supplies a fixed binary fixture, not video decoder I/O. */
static int read_fixture(struct prr_dec *d,struct prr_dec_meta *m,uint32_t *sites,size_t *n) {
    uint32_t h[4];float p[12];
    if(fread(h,sizeof h,1,stdin)!=1 || h[0]>X2V_DPC_MAX_SITES || h[1]>3 ||
       h[2]>65535 || h[3]<3888 || h[3]>4096)return -1;
    *n=h[0];
    if(fread(sites,4,*n,stdin)!=*n || fread(p,sizeof p,1,stdin)!=1)return -1;
    d->bayer=m->bayer=(uint8_t)h[1];
    m->sensel_range=(uint16_t)h[2]; d->stride=(int)h[3]*2;
    d->width=m->width=3888;d->height=m->height=2912;
    d->frame_bytes=d->stride*d->height;
    m->wb_red=p[0];m->wb_blue=p[1];m->gain=p[11];memcpy(m->matrix,p+2,sizeof m->matrix);
    d->fva=malloc(d->frame_bytes);
    return d->fva && fread(d->fva,d->frame_bytes,1,stdin)==1 && fgetc(stdin)==EOF ?0:-1;
}
#endif

int main(int argc,char **argv) {
    int rc=1;
    unsigned serial=0,index=0,h=0;
#ifdef X2V_ANDROID
    struct prr_movr r={0};
    int opened=0,decoder=0;
    if(argc!=7)return 2;
#else
    if(argc!=5)return 2;
#endif
    if(number(argv[2],2147483647u,&serial)||!serial||number(argv[3],2147483647u,&index)||
       (strcmp(argv[4],"off") && number(argv[4],40000u,&h)))return 2;
    struct prr_dec d={0};struct prr_dec_meta m={0};
    struct hdr_frame *f=calloc(1,sizeof *f);
    uint32_t *sites=malloc(sizeof *sites*X2V_DPC_MAX_SITES);size_t n=0;
    if(!f || !sites)goto done;
    if(strcmp(argv[4],"off")) {
        f->hlg=malloc(HDR_N*sizeof *f->hlg);
        if(!f->hlg)goto done;
        f->h=(float)h/10000.f;
    }
#ifdef X2V_ANDROID
    /* For an offline diagnostic build only. No listener, configuration or
     * device probing. Reuses the project's existing single-owner decoder. */
    FILE *map=fopen(argv[6],"rb");
    if(!map)goto done;
    int bad=x2v_dpc_read_col(map,sites,X2V_DPC_MAX_SITES,&n);
    if(fclose(map)||bad||!n)goto done;
    if(prr_movr_open(&r,argv[5]))goto done;
    opened=1;
    if(r.recovered || index>=r.count || r.width!=3888 || r.height!=2912 ||
       (memcmp(r.fourcc,"aprn",4)&&memcmp(r.fourcc,"aprh",4)))goto done;
    uint32_t cap=prr_movr_max_size(&r);
    if(!cap||cap>(32u<<20)||prr_dec_open(&d,cap,2))goto done;
    decoder=1;
    int len=prr_movr_read(&r,index,prr_dec_input(&d),d.stream_cap);
    if(len<=0||prr_dec_decode(&d,(uint32_t)len,&m))goto done;
#else
    if(read_fixture(&d,&m,sites,&n))goto done;
#endif
    if(hdr_render(&d,&m,sites,n,f)<0)goto done;
    if(!hdr_publish(argv[1],serial,index,f))rc=0;
done:
#ifdef X2V_ANDROID
    if(decoder)prr_dec_close(&d);
    if(opened)prr_movr_close(&r);
#else
    free(d.fva);
#endif
    if(f)free(f->hlg);
    free(f);free(sites);
    return rc;
}
