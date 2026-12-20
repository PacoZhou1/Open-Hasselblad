/* Standalone local validator/merger. Files only; no camera API or image
 * actuator commands. Uses the project's frozen little-endian TIFF helpers. */
#include "tiff_core.inc"
#include "native_pose.h"
#include <sys/statvfs.h>
#define COUNT(a) (sizeof(a)/sizeof(*(a)))
static char pending[4096];
static int owns_output;
static void cleanup(void){if(owns_output)unlink(pending);}
static void release(Ifd *d){
    for(unsigned i=0;i<d->n;i++)free(d->t[i].data);
    d->n=0;
}
static Tag *need(Ifd *d,unsigned id,unsigned type,unsigned n){
    Tag *s=find(d,id);
    if(!s || s->type!=type || s->count!=n)die("missing or malformed input tag");
    return s;
}
static void same(Ifd *a,Ifd *b,unsigned key){
    Tag *x=find(a,key),*y=find(b,key);
    if(!x||!y||x->type!=y->type||x->size!=y->size||memcmp(x->data,y->data,x->size))
        die("capture parameters changed");
}
static void require_pair(Ifd *a,int key,unsigned x,unsigned y){
    Tag *r=need(a,key,3,2);
    if(u16(r->data)!=x || u16(r->data+2)!=y)die("unexpected sensor crop");
}
typedef struct {
    Ifd root,exp;
    unsigned white;
    struct stat before;
} record;
static void load_frame(int in,layout *p,int f,record *all){
    record *self=&all[f];
    if(fstat(in,&self->before)||!S_ISREG(self->before.st_mode)||self->before.st_size<8)die("regular file required");
    for(int i=0;i<f;i++)
        if(all[i].before.st_dev==self->before.st_dev&&all[i].before.st_ino==self->before.st_ino)die("reused input");
    input_size=(uint64_t)self->before.st_size;
    unsigned char head[8];rd(in,0,head,8);
    if(memcmp(head,"II\052\0",4))die("requires little-endian TIFF");
    const uint16_t keys[]={272,274,330,34665,50708,50721,50728,50778};
    self->root=read_ifd(in,u32(head+4),keys,COUNT(keys));
    const char model[]="Hasselblad X2D II 100C";
    const char name[]="X2D II 100C";
    if(memcmp(need(&self->root,272,2,sizeof name)->data,name,sizeof name))die("unexpected camera model");
    if(memcmp(need(&self->root,50708,2,sizeof model)->data,model,sizeof model))die("not X2D II 100C");
    unsigned angle=scalar(&self->root,274);
    if(!angle||angle>8)die("orientation");
    const uint16_t tags[]={256,257,258,259,262,273,277,278,279,284,33422,50714,50717,50719,50720};
    Ifd raw=read_ifd(in,scalar(&self->root,330),tags,COUNT(tags));
    if(scalar(&raw,256)!=11904||scalar(&raw,257)!=8842||scalar(&raw,258)!=16||scalar(&raw,259)!=1||
       scalar(&raw,262)!=32803||scalar(&raw,277)!=1||scalar(&raw,278)!=8842||scalar(&raw,284)!=1||
       scalar(&raw,279)!=210510336)die("unsupported 3FR layout");
    self->white=scalar(&raw,50717);
    if(self->white<61440||self->white>65535)die("unknown white scale");
    require_pair(&raw,50719,128,96);
    require_pair(&raw,50720,11656,8742);
    const uint8_t rggb[]={0,1,1,2};
    if(find(&raw,33422)&&memcmp(need(&raw,33422,1,4)->data,rggb,4))die("wrong CFA");
    Tag *bl=need(&raw,50714,5,1);
    if(u32(bl->data)!=4096 || u32(bl->data+4)!=1)die("unexpected black level");
    uint64_t pos=scalar(&raw,273);
    if(pos<8||pos+210510336>input_size||(pos&1))die("invalid payload bounds");
    p->offset[f]=pos+2*(11904*96+128);
    p->fd[f]=in;
    release(&raw);
    const uint16_t exif[]={33434,33437,34855,37386};
    self->exp=read_ifd(in,scalar(&self->root,34665),exif,COUNT(exif));
    for(unsigned i=0;i<COUNT(exif);i++){
        if(exif[i]==34855){
            if(!scalar(&self->exp,34855))die("ISO");
        }else{
            Tag *s=need(&self->exp,exif[i],5,1);
            if(!u32(s->data) || !u32(s->data+4))die("exposure or focal length");
        }
        same(&all[0].exp,&self->exp,exif[i]);
    }
    Tag *matrix=need(&self->root,50721,10,9),*wb=need(&self->root,50728,5,3);
    for(int i=0;i<9;i++)if(!u32(matrix->data+8*i+4))die("colour matrix");
    for(int i=0;i<3;i++)if(!u32(wb->data+8*i) || !u32(wb->data+8*i+4))die("white balance");
    same(&all[0].root,&self->root,50721);
    if(find(&all[0].root,50778)||find(&self->root,50778))
        same(&all[0].root,&self->root,50778);
    same(&all[0].root,&self->root,274);
}
static uint64_t header(int fd,Ifd *first,int simulated,unsigned white){
    Ifd out={0};
    const char *label=simulated?"X2V Auto6 TEST ONLY":"X2V Auto6 UNCALIBRATED";
    const char sw[]="X2V Auto6 offline C 1";
    const uint32_t w=23310,h=17482,bytes=w*h*2;
    unsigned char grbg[]={1,0,2,1},planes[]={0,1,2};
    unsigned char version[]={1,4,0,0},minimum[]={1,1,0,0};
    uint16_t repeat[]={2,2};
    uint32_t active[]={0,0,h,w},crop[]={w,h},origin[]={0,0},black[]={4096,1};
    word(&out,254,4,0);word(&out,256,4,w);word(&out,257,4,h);
    word(&out,258,3,16);word(&out,259,3,1);word(&out,262,3,32803);
    add(&out,271,2,4,"X2V");add(&out,272,2,(uint32_t)strlen(label)+1,label);
    word(&out,273,4,0);copy(&out,first,274,1);
    word(&out,277,3,1);word(&out,278,4,h);word(&out,279,4,bytes);
    word(&out,284,3,1);add(&out,305,2,sizeof(sw),sw);
    add(&out,33421,3,2,repeat);add(&out,33422,1,4,grbg);
    add(&out,50706,1,4,version);add(&out,50707,1,4,minimum);
    add(&out,50708,2,(uint32_t)strlen(label)+1,label);
    add(&out,50710,1,3,planes);word(&out,50711,3,1);
    add(&out,50714,5,1,black);word(&out,50717,4,white);
    add(&out,50719,4,2,origin);add(&out,50720,4,2,crop);
    copy(&out,first,50721,1);copy(&out,first,50728,1);
    word(&out,50778,3,find(first,50778)?scalar(first,50778):0);
    add(&out,50829,4,4,active);
    uint8_t buf[4096]={0};memcpy(buf,"II\052\0",4);
    p32(buf+4,8);p16(buf+8,(uint16_t)out.n);
    unsigned next=14+12*out.n;
    p32(find(&out,273)->data,sizeof buf);
    qsort(out.t,out.n,sizeof(Tag),cmp_tag);
    for(unsigned i=0;i<out.n;i++){
        Tag *s=&out.t[i];unsigned char *e=buf+10+12*i;
        p16(e,s->id);p16(e+2,s->type);p32(e+4,s->count);
        if(s->size<=4)memcpy(e+8,s->data,s->size);
        else {
            if(next+s->size>sizeof buf)die("tag overflow");
            p32(e+8,next);
            memcpy(buf+next,s->data,s->size);next+=(s->size+1)&~1u;
        }
    }
    release(&out);
    wr(fd,buf,sizeof buf);
    if(ftruncate(fd,bytes+(off_t)sizeof buf))die("reserve DNG");
    return sizeof buf;
}
static int unchanged(const record *before,int fd,const char *path){
    struct stat s,named;
    if(fstat(fd,&s)||lstat(path,&named)||s.st_dev!=named.st_dev||s.st_ino!=named.st_ino)return 0;
    const struct stat *t=&before->before;
#ifdef __APPLE__
#define MTIME st_mtimespec
#define CTIME st_ctimespec
#else
#define MTIME st_mtim
#define CTIME st_ctim
#endif
    return s.st_size==t->st_size && s.st_ino==t->st_ino && s.st_dev==t->st_dev &&
           s.MTIME.tv_sec==t->MTIME.tv_sec && s.MTIME.tv_nsec==t->MTIME.tv_nsec &&
           s.CTIME.tv_sec==t->CTIME.tv_sec && s.CTIME.tv_nsec==t->CTIME.tv_nsec;
}
int main(int argc,char **argv){
    if(argc!=9 || (strcmp(argv[1],"--check") && strcmp(argv[1],"--test-fixture") && strcmp(argv[1],"--merge-rggb"))){
        fprintf(stderr,"usage: %s --check|--test-fixture|--merge-rggb NEW.dng f0.3FR ... f5.3FR\n",argv[0]);
        return 2;
    }
    limit_resource(RLIMIT_CORE,0);
    limit_resource(RLIMIT_FSIZE,900u*1024*1024);
    limit_resource(RLIMIT_CPU,120);
#ifdef __linux__
    limit_resource(RLIMIT_AS,64u*1024*1024);
#endif
    int checking=!strcmp(argv[1],"--check");
    const char *dest=argv[2];
    size_t len=strlen(dest);
    if(!checking){
        if(len<5||len>3900||strcmp(dest+len-4,".dng"))die("expected new .dng path");
        struct stat exists;
        if(!lstat(dest,&exists)||errno!=ENOENT)die("output already exists or inaccessible");
    }
    layout plan={.w=11656,.h=8742,.stride=11904,.phase={0,1,3,2}};
    record group[6]={0};
    for(int k=0;k<6;k++){
        int fd=open(argv[3+k],O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
        if(fd<0)die("open source");
        load_frame(fd,&plan,k,group);
    }
    /* Shot-specific saturation tags differ slightly even with AE locked.
     * Preserve codes as captured and report the common usable range. */
    unsigned white=65535,highest=0;
    for(int k=0;k<6;k++){
        if(group[k].white<white)white=group[k].white;
        if(group[k].white>highest)highest=group[k].white;
    }
    if(highest-white>256)die("incompatible white levels");
    printf("white %u..%u\n",white,highest);
    if(optical_check(&plan))die("ambiguous, moving or off-grid");
    if(stable_light(&plan))die("insufficient exposure, colour consistency or local stability");
    if(!checking){
        snprintf(pending,sizeof(pending),"%s.partial.XXXXXX",dest);
        if(atexit(cleanup))die("cleanup");
        int fd=mkstemp(pending);
        if(fd<0)die("exclusive partial output");
        owns_output=1;
        struct statvfs fs;
        if(fstatvfs(fd,&fs)||!fs.f_frsize ||
           fs.f_bavail<(815014936ull+64ull*1024*1024+fs.f_frsize-1)/fs.f_frsize)
            die("insufficient space");
        plan.fd[6]=fd;
        plan.offset[6]=header(fd,&group[0].root,!strcmp(argv[1],"--test-fixture"),white);
        if(x2v_auto6_fd(&plan)||fsync(fd)||close(fd))die("merge or sync");
    }
    for(int i=0;i<6;i++){
        if(!unchanged(&group[i],plan.fd[i],argv[3+i])||close(plan.fd[i]))die("source changed");
        release(&group[i].root);release(&group[i].exp);
    }
    if(!checking){
        if(publish_noreplace(pending,dest))die("publish without overwrite");
        owns_output=0;
    }
    puts(checking?"PASS optical check":"PASS 23310x17482 GRBG");
    return 0;
}
