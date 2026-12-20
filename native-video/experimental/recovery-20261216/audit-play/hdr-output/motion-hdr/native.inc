/* Only the decoder endpoint is replaced. Input must match the original
 * compressed MOV sample; feed back the exact corresponding linear plane. */
static int test_low;
int test_statvfs(int fd,struct statvfs *v){
    int rc=fstatvfs(fd,v);
    if(!rc){
        v->f_frsize=4096;
        v->f_blocks=8192;
        v->f_bavail=test_low?2048:5000;
    }
    return rc;
}
int duss_hal_msdec_decstrm(void *d,void *arg) {
    (void)d;
    void *stream=prr_getp(arg,PRR_DARG_STREAM);
    void *input=prr_getp(stream,PRR_STREAM_HANDLE);
    unsigned len=prr_get32(stream,PRR_STREAM_WRITTEN);
    assert(idx==checked&&idx>=0&&idx<90&&table.sizes[idx]==len);
    assert(!memcmp(input,blob+table.offsets[idx],len));checked++;
    void *frame=prr_getp(arg,PRR_DARG_FRAME);
    uint8_t *out=prr_getp(frame,PRR_FRAME_HANDLE);
    unsigned sp=prr_get32(frame,PRR_DFRAME_STRIDE);
    float params[12];
    assert(sp==7936&&fread(params,4,12,stdin)==12);
    for(unsigned y=0;y<2912;y++)assert(fread(out+y*sp,2,3888,stdin)==3888);
    prr_put16(arg,PRR_DARG_HSIZE,3888);prr_put16(arg,PRR_DARG_VSIZE,2912);
    prr_put16(arg,PRR_DARG_RANGE,65279);
    prr_putf(arg,PRR_DARG_WB_RED,params[0]);prr_putf(arg,PRR_DARG_WB_BLUE,params[1]);
    memcpy((uint8_t*)arg+PRR_DARG_MATRIX,params+2,9*4);
    prr_putf(arg,PRR_DARG_GAIN,params[11]);return 0;
}
static void ready(void){
    pthread_mutex_lock(&still.mu);
    while(still.running)pthread_cond_wait(&still.release,&still.mu);
    assert(!still.queued&&!still.drawing);
    pthread_mutex_unlock(&still.mu);
}
int main(int argc,char **argv){
    assert(argc==3&&!prr_movr_open(&table,argv[1])&&table.count==90);
    blob=mmap(NULL,table.file_size,PROT_READ,MAP_PRIVATE,table.fd,0);assert(blob!=MAP_FAILED);
    assert(fread(display_map.sites,4,5091,stdin)==5091);display_map.count=5091;
    struct player v={.compact=1,.scale=4,.banks=1,.threads=3,.ahead_idx=-1};
    strcpy(v.dir,"play");
    still_init("still");assert(still.path);
    int stress=!strcmp(argv[2],"stress"),plain=!strcmp(argv[2],"plain"),pipeline=!strcmp(argv[2],"pipeline");
    motion.enabled=1;
    char op[640];snprintf(op,sizeof op,"%s %s",plain?"open":"open-hdr",argv[1]);
    for(idx=0;idx<90;idx++){
        if(stress&&idx==75)apply_cmd(&v,"motion-off");
        if(stress)test_low=idx>=35&&idx<40;
        if(!idx)apply_cmd(&v,op);
        else {v.next_ms=now_ms()-1;tick_play(&v);}
        if(!pipeline||idx==89)join_write(&v);
        assert(!v.skipped&&v.fps==30&&v.phase==PH_PLAYING&&v.index==idx&&v.generation==idx+1);
        assert(v.out_w==(idx==89?972:486)&&checked==idx+1);
        if(plain)assert(!motion.pool&&!motion.active&&!motion.table_ok);
        if(!pipeline){
            assert(atomic_load(&v.published)==v.generation&&!atomic_load(&v.publish_error));
            printf("frame %d %d %d %d\n",idx,v.generation,v.repaired,v.view.motion_base!=NULL);fflush(stdout);
            assert(fgetc(stdin)=='x');
        }
    }
    v.next_ms=now_ms()-1;tick_play(&v);ready();
    unsigned n=still_offer();
    assert(v.phase==PH_ENDED&&v.index==89&&n&&checked==90);
    printf("end %u\n",n);fflush(stdout);assert(fgetc(stdin)=='x');
    snprintf(op,sizeof op,"hdr-release %u",n);apply_cmd(&v,op);
    apply_cmd(&v,"stop");ready();
    assert(v.phase==PH_IDLE&&!outstanding&&!v.reading&&!v.writing&&!motion.pool&&!motion.active);
    free(v.ppm);munmap((void*)blob,table.file_size);prr_movr_close(&table);return 0;
}
