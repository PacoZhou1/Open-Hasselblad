/* Actual MOV reader and player state machine. A host-only fake synchronous
 * decoder verifies every byte handed to the device; not a speed estimate. */
#include <assert.h>
#include <sys/mman.h>
#define main prr_main_unused
#include "prr_play.c"
#undef main
#include "prr_dec.c"
#ifndef EXPECT_PAIR
#define EXPECT_PAIR 1
#endif
static int mode,idx,outstanding,series,checked,armed,firstalloc;
static struct prr_movr table;
static const unsigned char *blob;
static void *synced;
int prr_hal_init(void){return 0;}
int duss_hal_device_open(const char*n,void*c,void**p){ *p=(void*)n;return 0; }
int duss_hal_device_start(void*d,void*c){return 0;}
int duss_hal_device_get_state(void*d,uint8_t*s){return -1;}
int duss_hal_device_close(void*d){return 0;}
int duss_hal_mem_alloc(void*d,void**p,uint32_t n,uint32_t a,uint32_t f,uint32_t heap){
    if(++series==3 && mode==1)return -ENOMEM;
    *p=calloc(n,1); assert(*p); outstanding++;
    if(series==1)firstalloc=(heap==PRR_MEM_CACHED);
    return 0;
}
int duss_hal_mem_free(void*d){free(d); outstanding--;return 0;}
int duss_hal_mem_map(void*d,void**p){
    if(series==3&&mode==2)return -EIO;
    *p=d;return 0;
}
int duss_hal_mem_sync(void*b,int dir){synced=b;return armed==2?-EIO:0;}
int duss_hal_msdec_parse_header(void*d,void*hdr){
    if(firstalloc)assert(prr_getp(hdr,PRR_DHDR_PTR)==synced);
    prr_put32(hdr,PRR_DHDR_WIDTH,64);prr_put32(hdr,PRR_DHDR_HEIGHT,48);return 0;
}
int duss_hal_msdec_decstrm(void *d,void *arg){
    void *stream=prr_getp(arg,PRR_DARG_STREAM);
    void *p=prr_getp(stream,PRR_STREAM_HANDLE);
    unsigned len=prr_get32(stream,PRR_STREAM_WRITTEN);
    assert(idx>=0&&(unsigned)idx<table.count&&len==table.sizes[idx]);
    if(idx%61==1)usleep(500);
    assert(!memcmp(blob+table.offsets[idx],p,len));
    checked++;
    return armed==1?-EIO:0;
}
int main(int argc,char **argv){
    assert(argc==3&&!prr_movr_open(&table,argv[1]));
    blob=mmap(NULL,table.file_size,PROT_READ,MAP_PRIVATE,table.fd,0);assert(blob!=MAP_FAILED);
    struct player v={.scale=4,.threads=1,.ahead_idx=-1};
    snprintf(v.dir,sizeof v.dir,"%s",argv[2]);
    for(mode=0;mode<5;mode++){
        series=armed=idx=0;
        open_clip(&v,argv[1]);
        assert(v.phase==PH_PLAYING&&v.count==(int)table.count);
        assert(outstanding==(!EXPECT_PAIR||mode==1||mode==2?2:3));
        v.fps=.01; /* Avoid any wall-time drops in this continuity case. */
        for(idx=1;idx<v.count;idx++){
            if(idx==3){
                apply_cmd(&v,"pause");tick_play(&v);
                assert(v.phase==PH_PAUSED&&v.index==2);
                apply_cmd(&v,"resume");assert(v.phase==PH_PLAYING);
            }
            if(idx==6&&mode>=3)armed=mode-2;
            v.next_ms=now_ms()-1;
            tick_play(&v);
            if(armed){assert(v.phase==PH_ERROR);break;}
            assert(v.index==idx&&v.phase==PH_PLAYING);
            if(mode!=0&&idx==17)break;
        }
        if(mode==0){
            v.next_ms=now_ms()-1;tick_play(&v);
            assert(v.phase==PH_ENDED&&!v.skipped);
        }
        apply_cmd(&v,"stop");
        assert(v.phase==PH_IDLE&&!outstanding&&!v.reading&&!v.writing);
    }
    free(v.ppm);
    munmap((void*)blob,table.file_size);prr_movr_close(&table);
    printf("PASS byte comparisons=%u incl. EOF, pause/resume, allocation/map fallback, decode/sync failures\n",checked);
    return 0;
}
