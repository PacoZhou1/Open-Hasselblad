/* Test body appended to the existing checked MOV/decoder harness. */
static uint16_t *planes[3];
static float params[3][12];
int duss_hal_msdec_decstrm(void *d,void *arg) {
    (void)d;
    void *stream=prr_getp(arg,PRR_DARG_STREAM);
    void *input=prr_getp(stream,PRR_STREAM_HANDLE);
    unsigned len=prr_get32(stream,PRR_STREAM_WRITTEN);
    int k;
    for(k=0;k<3;k++)if(table.sizes[k]==len && !memcmp(input,blob+table.offsets[k],len))break;
    assert(k<3);checked++;
    void *frame=prr_getp(arg,PRR_DARG_FRAME);
    uint8_t *out=prr_getp(frame,PRR_FRAME_HANDLE);
    unsigned sp=prr_get32(frame,PRR_DFRAME_STRIDE);
    assert(sp==7936);
    for(unsigned y=0;y<2912;y++)memcpy(out+y*sp,planes[k]+y*3888,3888*2);
    prr_put16(arg,PRR_DARG_HSIZE,3888);prr_put16(arg,PRR_DARG_VSIZE,2912);
    prr_put16(arg,PRR_DARG_RANGE,65279);
    prr_putf(arg,PRR_DARG_WB_RED,params[k][0]);prr_putf(arg,PRR_DARG_WB_BLUE,params[k][1]);
    memcpy((uint8_t*)arg+PRR_DARG_MATRIX,params[k]+2,9*4);
    prr_putf(arg,PRR_DARG_GAIN,params[k][11]);return 0;
}
static void done(void){
    pthread_mutex_lock(&still.mu);
    while(still.running)pthread_cond_wait(&still.release,&still.mu);
    assert(!still.queued&&!still.drawing);
    pthread_mutex_unlock(&still.mu);
}
static unsigned matching(const struct player *v,const char *refs,int ref){
    done();
    unsigned serial=still_offer();
    assert(serial>0);
    const char *fmt[3]={"base","gain","sdr"};
    for(int k=0;k<3;k++){
        char file[1024];
        snprintf(file,sizeof file,"%s/%s-%u.ppm",still.path,fmt[k],serial);
        FILE *a=fopen(file,"rb");assert(a);
        snprintf(file,sizeof file,"%s/%s-%d.ppm",refs,fmt[k],ref);
        FILE *b=fopen(file,"rb");assert(b);
        uint8_t first[16384],second[16384];size_t len,total=0;
        while((len=fread(first,1,sizeof first,a))>0){
            assert(fread(second,1,len,b)==len&&!memcmp(first,second,len));
            if(k==2)assert(!memcmp(first,v->ppm+total,len));
            total+=len;
        }
        assert(total==v->ppm_len && fgetc(b)==EOF);
        fclose(a);fclose(b);
    }
    return serial;
}
static void release_pair(struct player *v,unsigned n){
    char cmd[80];snprintf(cmd,sizeof cmd,"hdr-release %u\n",n);apply_cmd(v,cmd);
}
int main(int argc,char **argv){
    assert(argc==5&&!prr_movr_open(&table,argv[1])&&table.count==3);
    blob=mmap(NULL,table.file_size,PROT_READ,MAP_PRIVATE,table.fd,0);assert(blob!=MAP_FAILED);
    unsigned n=0;
    assert(fread(&n,4,1,stdin)==1&&n==5091);
    assert(fread(display_map.sites,4,n,stdin)==n);
    display_map.count=n;
    for(int i=0;i<3;i++){
        assert(fread(params[i],4,12,stdin)==12);
        planes[i]=malloc(3888*2912*2);
        assert(planes[i]&&fread(planes[i],2,3888*2912,stdin)==3888*2912);
    }
    struct player v={.compact=1,.scale=4,.banks=1,.threads=3,.ahead_idx=-1};
    snprintf(v.dir,sizeof v.dir,"%s",argv[2]);
    open_clip(&v,argv[1]);assert(v.phase==PH_PLAYING&&v.out_w==486);
    apply_cmd(&v,"pause");
    assert(v.phase==PH_PAUSED&&v.out_w==972&&!still.running&&!still.seq);
    apply_cmd(&v,"stop");assert(!outstanding);
    still_init(argv[2]);assert(!still.path);
    still_init(argv[4]);assert(still.path);
    open_clip(&v,argv[1]);
    assert(v.phase==PH_PLAYING&&!still.running&&!still.seq);
    apply_cmd(&v,"pause");
    assert(v.phase==PH_PAUSED&&v.out_w==972&&v.index==0);
    unsigned a=matching(&v,argv[3],4);
    char middle[32];snprintf(middle,sizeof middle,"%d",(int)(1500/v.fps));
    assert(seek_ms(&v,middle,argv[1])&&v.index==1&&v.phase==PH_PAUSED);
    unsigned b=matching(&v,argv[3],5);
    assert(a<b&&v.repaired==2);
    release_pair(&v,a);release_pair(&v,a);assert(still_offer()==b);
    apply_cmd(&v,"resume");assert(v.phase==PH_PLAYING&&!still_offer());
    release_pair(&v,b);
    v.next_ms=now_ms()-1;tick_play(&v);
    assert(v.index==2&&v.out_w==972&&v.phase==PH_PLAYING&&!still_offer());
    v.next_ms=now_ms()-1;tick_play(&v);
    assert(v.phase==PH_ENDED);
    unsigned c=matching(&v,argv[3],6);
    assert(c>b); release_pair(&v,c);
    /* Hold all three leases, reject the fourth, then allow a new request. */
    unsigned serials[3];
    for(int i=0;i<3;i++){
        assert(seek_ms(&v,"0",argv[1]));done();
        serials[i]=still_offer();assert(serials[i]);
    }
    assert(seek_ms(&v,middle,argv[1]));done();
    assert(!still_offer()&&v.phase==PH_PAUSED&&v.out_w==972);
    for(int i=0;i<3;i++)release_pair(&v,serials[i]);
    /* No /state reader ever observed this result. It must be reclaimable. */
    assert(seek_ms(&v,"0",argv[1]));done();
    assert(atomic_load(&still.ready));apply_cmd(&v,"resume");
    for(int i=0;i<3;i++)assert(!still.retained[i]);
    for(int i=0;i<8;i++){
        apply_cmd(&v,"pause");
        if(i%2)usleep(500);
        assert(seek_ms(&v,middle,argv[1]));
        apply_cmd(&v,"resume");
        assert(v.phase==PH_PLAYING&&still_offer()==0);
    }
    /* Block output in the private test directory, retaining original SDR. */
    char lock[1024];snprintf(lock,sizeof lock,"%s/.frame-lock",still.path);
    FILE *fd=fopen(lock,"w");assert(fd);fclose(fd);
    apply_cmd(&v,"pause");done();
    assert(!still_offer()&&v.phase==PH_PAUSED&&v.out_w==972&&v.index==1);
    assert(unlink(lock)==0);
    assert(seek_ms(&v,"0",argv[1]));
    apply_cmd(&v,"stop");done();
    assert(!still_offer()&&v.phase==PH_IDLE&&!outstanding);
    open_clip(&v,argv[1]);apply_cmd(&v,"pause");
    unsigned last=matching(&v,argv[3],4);
    assert(last>serials[2]);apply_cmd(&v,"stop");release_pair(&v,last);
    assert(!outstanding&&v.phase==PH_IDLE&&!v.reading&&!v.writing);
    free(v.ppm);munmap((void*)blob,table.file_size);prr_movr_close(&table);
    for(int i=0;i<3;i++)free(planes[i]);
    printf("PASS input_byte_checks=%d, SDR/paired pixel equality at pause, seek (2 repairs), end, reopen; lease cap, failed output, cancellation, release\n",checked);
    return 0;
}
