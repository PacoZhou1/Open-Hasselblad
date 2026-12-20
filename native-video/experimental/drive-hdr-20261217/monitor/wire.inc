/* Single writer in the monitor thread. All inputs live in the owned tmpfs.
 * Header L1 pid lease serial slot nativeID sourceUs captureWallMs.
 * ACK L1 pid lease retiredThrough; D1 pid lease discarded. retires one
 * rejected image pair without advancing past a front buffer still on screen. */
#ifndef MON_ROOT
#define MON_ROOT "/tmp/x2v-live/monitor"
#define MON_RUN  "/tmp/x2v-product"
#define MON_LIVE "/tmp/x2v-live"
#endif
#define MON_SAFE_INTEGER 9007199254740991ULL
static uint64_t mon_wall(void);
static int mon_num(const char **p,uint64_t *n);
static int mon_parse(const char *s,uint64_t pid,uint64_t *lease,uint64_t *value);
static int mon_read(const char *path,char *text,size_t cap) {
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0)return 0;
    ssize_t n=read(fd,text,cap);
    close(fd);
    if(n<=0 || (size_t)n>=cap || memchr(text,0,(size_t)n))return 0;
    while(n && (text[n-1]=='\n'||text[n-1]=='\r'))n--;
    text[n]=0;
    return n>0;
}
/* Only the flat, compact state.json written by D2's report_line is valid. */
static int mon_field(const char *doc,const char *key,const char *value) {
    const char *p=strstr(doc,key);
    if(!p || strstr(p+1,key))return 0;
    p+=strlen(key);
    size_t n=strlen(value);
    return !strncmp(p,value,n) && (p[n]==','||p[n]=='}');
}
static int mon_number(const char *doc,const char *key,uint64_t *out) {
    const char *p=strstr(doc,key);
    if(!p || strstr(p+1,key))return 0;
    p+=strlen(key);
    return mon_num(&p,out) && (*p==','||*p=='}');
}
#define MF(k,v) mon_field(s,"\"" #k "\":",#v)
static int mon_state_ok(const char *s,uint64_t pid,uint64_t boot_s) {
    uint64_t stamp=0,owner=0;
    return s[0]=='{' && s[strlen(s)-1]=='}' && MF(schema,1) && MF(boot_pending,0) &&
        MF(fresh,true) && MF(backend_ready,true) && MF(gui_ready,true) &&
        MF(mode,"video") && MF(session,"up") && MF(usb_hold,false) && MF(job_kind,"") &&
        MF(codec,"prores_raw") && (MF(phase,"idle") || MF(phase,"saved")) &&
        (MF(temperature_status,"low")||MF(temperature_status,"moderate")) &&
        mon_field(s,"\"profile_id\":","\"raw_3920_2946_" MON_RATE "\"") &&
        mon_number(s,"\"source_pid\":",&owner) && owner==pid &&
        mon_number(s,"\"uptime\":",&stamp) && stamp && boot_s>=stamp && boot_s-stamp<=2;
}
#undef MF
static int mon_absent(const char *path) { return access(path,F_OK)==-1 && errno==ENOENT; }
static int mon_authorized(uint64_t pid,uint64_t wall_ms,uint64_t boot_s,uint64_t *lease) {
    char line[256],doc[2048];uint64_t request_ms=0,owner=0;
    const char *p=line;
    // A Qt PUT may momentarily truncate a request. Do not publish on such
    // a read, but distinguish it from an actual revocation or an expired lease.
    if(!mon_read(MON_ROOT "/request",line,sizeof line))return 0;
    if(!mon_parse(line,pid,lease,&request_ms) || !request_ms || request_ms<*lease)return -1;
    /* The UI may renew between the caller's wall sample and open/read. A
     * timestamp is only in the future if it is still ahead after that read.
     * Do not widen the age limit, nor grant a request on a clock rollback. */
    if(wall_ms<request_ms)wall_ms=mon_wall();
    if(wall_ms<request_ms || wall_ms-request_ms>=1000)return -1;
    return mon_read(MON_LIVE "/service.pid",line,sizeof line) &&
        mon_num(&p,&owner) && !*p && owner==pid &&
        mon_read(MON_LIVE "/session",line,sizeof line) && !strcmp(line,"up") &&
        mon_absent(MON_RUN "/shutdown-requested") && mon_absent(MON_LIVE "/drive-lost") &&
        mon_absent(MON_LIVE "/video-afc.stop") &&
        mon_read(MON_RUN "/state.json",doc,sizeof doc) && mon_state_ok(doc,pid,boot_s) ? 1:-1;
}
struct mon_slots {
    uint64_t lease,serial,acked,live[3];
};
static int mon_slot(struct mon_slots *a,uint64_t pid,uint64_t lease) {
    if(!lease || lease<a->lease)return -1;
    if(lease!=a->lease) {
        a->lease=lease;a->acked=a->serial;
        memset(a->live,0,sizeof a->live);
    }
    char line[160];uint64_t epoch=0,ack=0;
    if(mon_read(MON_ROOT "/ack",line,sizeof line)) {
        int drop=line[0]=='D';
        if(drop) {
            /* A partial Qt PUT must never retire a shorter, older serial. */
            size_t n=strlen(line);
            if(n>3 && line[n-1]=='.') {line[n-1]=0;line[0]='L';}
        }
        if(mon_parse(line,pid,&epoch,&ack) && epoch==lease && ack>a->acked && ack<=a->serial) {
            if(drop) {
                for(int i=0;i<3;i++) if(a->live[i]==ack) a->live[i]=0;
            } else a->acked=ack;
        }
    }
    for(int i=0;i<3;i++) {
        int k=(int)((a->serial+(unsigned)i)%3u);
        if(a->live[k]<=a->acked)return k;
    }
    return -1;
}
static int mon_num(const char **p,uint64_t *n) {
    uint64_t v=0;const char *s=*p;
    if(*s<'0'||*s>'9')return 0;
    do {
        v=v*10+(unsigned)(*s++-'0');
        if(v>MON_SAFE_INTEGER)return 0;
    }while(*s>='0'&&*s<='9');
    *p=s;*n=v;return 1;
}
static int mon_parse(const char *s,uint64_t pid,uint64_t *lease,uint64_t *value) {
    uint64_t owner=0;
    if(strncmp(s,"L1 ",3))return 0;
    s+=3;
    return mon_num(&s,&owner) && owner==pid && *s++==' ' && mon_num(&s,lease) && *lease &&
           *s++==' ' && mon_num(&s,value) && !*s;
}

static int mon_put(int fd,const void *ptr,size_t n) {
    const uint8_t *p=ptr;
    while(n) {
        ssize_t k=write(fd,p,n);
        if(k<0 && errno==EINTR) continue;
        if(k<=0) return 0;
        p+=k;
        n-=(size_t)k;
    }
    return 1;
}
static int mon_stage(const char *name,int ppm,const uint8_t *bytes,size_t size) {
    const char header[]="P6\n486 364\n255\n";
    char partial[160];
    int len=snprintf(partial,sizeof partial,"%s.part",name);
    if(len<=0 || (size_t)len>=sizeof partial)return 0;
    int fd=open(partial,O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK,0644);
    if(fd<0)return 0;
    int ok=(!ppm || mon_put(fd,header,sizeof header-1)) && mon_put(fd,bytes,size);
    if(close(fd) || !ok || rename(partial,name)) {
        unlink(partial);
        return 0;
    }
    return 1;
}
static int mon_stage_images(int slot,const uint8_t *planes,uint8_t *rgb) {
    char path[144];
    if(slot<0 || slot>2)return 0;
    snprintf(path,sizeof path,MON_ROOT "/base%d.ppm",slot);
    if(!mon_stage(path,1,planes,mon_N*3))return 0;
    for(int i=0;i<mon_N;i++) rgb[3*i]=rgb[3*i+1]=rgb[3*i+2]=planes[3*mon_N+i];
    snprintf(path,sizeof path,MON_ROOT "/gain%d.ppm",slot);
    return mon_stage(path,1,rgb,mon_N*3);
}
