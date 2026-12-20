/* The existing writer is the sole file publisher. The owner changes its
 * ticket only beyond join_write. No ordinary open creates a motion folder. */
#include <sys/statvfs.h>
#define M_PATH "/tmp/x2v-prr-motion"
enum { M_SLOTS=3,M_BYTES=486*364*3,M_RESERVE=8*1024*1024 };
struct m_buffer { uint8_t base[M_BYTES],gain[M_BYTES]; };
static struct {
    struct m_buffer *pool,*posted;
    int enabled,want,active,fd,table_ok;
    unsigned live[M_SLOTS],high,ticket,index;
    _Atomic int backpressure;
} motion;
static void m_file(char file[48],int kind,unsigned n) {
    snprintf(file,48,"%s-%u.ppm",kind?"gain":"base",n);
}
static void m_drop(int slot){
    if(!motion.live[slot])return;
    char f[48];
    for(int k=0;k<2;k++){
        m_file(f,k,motion.live[slot]);
        (void)unlinkat(motion.fd,f,0);
    }
    motion.live[slot]=0;
}
static void m_flush(void){
    if(!motion.active)return;
    for(int i=0;i<M_SLOTS;i++)m_drop(i);
    motion.posted=NULL;
    motion.high=motion.ticket=0;
    atomic_store(&motion.backpressure,0);
}
static void m_close(void){
    if(!motion.active)return;
    m_flush();
    (void)unlinkat(motion.fd,"ack",0);
    close(motion.fd);
    (void)rmdir(M_PATH);
    free(motion.pool);motion.pool=NULL;
    motion.active=0;
}
static int m_room(unsigned n) {
    struct statvfs fs;
    if(fstatvfs(motion.fd,&fs))return 0;
    uint64_t page=fs.f_frsize;
    if(page<512u||page>65536u||!fs.f_blocks||fs.f_bavail>fs.f_blocks)return 0;
    return fs.f_bavail>=(M_RESERVE+page-1)/page+n*((M_BYTES+15+page-1)/page)+2;
}
static void m_open(const struct player *p) {
    int requested=motion.want;
    motion.want=0;
    if(!motion.enabled||!requested||!still.path||!p->banks||!p->compact||
       p->scale!=4||!display_map.count||mkdir(M_PATH,0700))return;
    motion.fd=open(M_PATH,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if(motion.fd<0){(void)rmdir(M_PATH);return;}
    motion.active=1;
    if(!m_room(2)||!(motion.pool=calloc(2,sizeof *motion.pool))){m_close();return;}
    if(!motion.table_ok){x2v_motion_tables();motion.table_ok=1;}
}
static int m_number(const char **src,unsigned *result,char end){
    const char *s=*src;
    unsigned v=0;
    if(*s<'0'||*s>'9')return 0;
    for(;*s>='0'&&*s<='9';s++){
        if(v>214748364u)return 0;
        v=v*10u+(unsigned)(*s-'0');
    }
    if(v>2147483647u||*s!=end)return 0;
    *src=s+1;*result=v;return 1;
}
/* Console may miss any number of notices. A complete acknowledgment is an
 * inclusive high watermark plus the exact set still owned by the UI. Do not
 * release anything on partial writes or ambiguous/malformed watermark data. */
static void m_reap(void){
    if(!motion.high)return;
    int fd=openat(motion.fd,"ack",O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return;
    char text[96];
    ssize_t n=read(fd,text,sizeof text-1);
    close(fd);
    if(n<11||n>64||memcmp(text,"M1 ",3))return;
    text[n]=0;
    const char *s=text+3;
    unsigned high,a,b,c;
    if(!m_number(&s,&high,' ')||!m_number(&s,&a,' ')||!m_number(&s,&b,' ')||
       !m_number(&s,&c,'\n')||s!=text+n||!high||high>motion.high||
       a>high||b>high||c>high||(a&&(a==b||a==c))||(b&&b==c))return;
    for(int k=0;k<M_SLOTS;k++){
        unsigned v=motion.live[k];
        if(v&&v<=high&&v!=a&&v!=b&&v!=c)m_drop(k);
    }
}
static int m_free_slot(void) {
    for(int i=0;i<M_SLOTS;i++)if(!motion.live[i])return i;
    return -1;
}
static int m_write_one(unsigned serial,int kind,const uint8_t *pixels){
    char name[48];m_file(name,kind,serial);
    int fd=openat(motion.fd,name,O_WRONLY|O_NOFOLLOW|O_CREAT|O_EXCL|O_CLOEXEC,0600);
    if(fd<0)return -1;
    const char header[]="P6\n486 364\n255\n";
    int bad=write_all(fd,header,sizeof header-1)||write_all(fd,pixels,M_BYTES);
    if(close(fd))bad=1;
    return bad?-1:0;
}
/* No "ready" file for motion: the existing atomic serial rename is the one
 * commit point for RGB and its pair. Writer failure drops HDR only. */
static int m_notice(char *dest,size_t cap){
    m_reap();
    int slot=m_free_slot(),good=0;
    if(slot>=0 && motion.posted && m_room(2)){
        unsigned s=motion.ticket;
        motion.live[slot]=s;
        if(!m_write_one(s,0,motion.posted->base) && m_room(1) &&
           !m_write_one(s,1,motion.posted->gain) && m_room(0)){
            motion.high=s;good=1;
        } else m_drop(slot);
    }
    atomic_store(&motion.backpressure,m_free_slot()<0 || (!good&&!m_room(2)));
    return snprintf(dest,cap,"M%d %u %u\n",good,motion.high,motion.index);
}
static int m_eligible(const struct player *p,const struct prr_dec_meta *meta){
    if(!motion.active||atomic_load(&motion.backpressure)||still.seq>=2147483647u||
       p->view.scale!=8||p->out_w!=486||p->out_h!=364||p->dec.sync_rc||
       meta->width!=3888||meta->height!=2912||meta->sensel_range!=65279||
       meta->bayer>3||meta->bayer!=p->dec.bayer||
       !(meta->gain>0.f&&meta->gain<=1024.f)||
       !(meta->wb_red>0.f&&meta->wb_red<=32.f)||
       !(meta->wb_blue>0.f&&meta->wb_blue<=32.f)||
       (p->fps!=24&&p->fps!=25&&p->fps!=30&&p->fps!=50))return 0;
    const char *n=strrchr(p->source,'/');
    if(strncmp(n?n+1:p->source,"X2V_PRR_",8))return 0;
    const float *a=meta->matrix;
    for(unsigned i=0;i<9;i++)if(!(a[i]>=-16.f&&a[i]<=16.f))return 0;
    float det=a[0]*(a[4]*a[8]-a[5]*a[7])-a[1]*(a[3]*a[8]-a[5]*a[6])+
              a[2]*(a[3]*a[7]-a[4]*a[6]);
    return det>1e-9f||det< -1e-9f;
}
