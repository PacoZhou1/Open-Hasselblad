#include <sys/statvfs.h>
#include <dirent.h>
static unsigned max_pages, max_images, free_pages=8192, pressure, probes;

static unsigned usage_pages(unsigned *images) {
    DIR *dir=opendir(still.path);assert(dir);
    unsigned pages=0,ppms=0,other=0;
    struct dirent *en;
    while((en=readdir(dir))) {
        if(!strcmp(en->d_name,".")||!strcmp(en->d_name,".."))continue;
        if(!strncmp(en->d_name,"base-",5)||!strncmp(en->d_name,"gain-",5))++ppms;
        else {
            assert(!strncmp(en->d_name,"ready-",6)||!strcmp(en->d_name,".ready"));
            ++other;
        }
        struct stat st;
        assert(!fstatat(dirfd(dir),en->d_name,&st,AT_SYMLINK_NOFOLLOW));
        pages+=(unsigned)((st.st_size+4095)/4096);
    }
    closedir(dir);
    if(ppms>max_images)max_images=ppms;
    if(pages>max_pages)max_pages=pages;
    assert(ppms<=2&&other<=1&&pages<=1039);
    *images=ppms;
    return pages;
}
int model_space(int fd,struct statvfs *s) {
    if(!pressure)return fstatvfs(fd,s);
    unsigned imgs=0,pages=usage_pages(&imgs);
    ++probes;
    if(pressure==5)return -1;
    memset(s,0,sizeof *s);
    s->f_bsize=s->f_frsize=4096;
    s->f_blocks=8192;
    s->f_bavail=(pressure<=4&&pressure==probes)?2047:free_pages-pages;
    return 0;
}
static void idle_worker(void) {
    pthread_mutex_lock(&still.mu);
    while(still.running)pthread_cond_wait(&still.release,&still.mu);
    assert(!still.drawing);
    pthread_mutex_unlock(&still.mu);
}
static void empty_dir(void) {
    idle_worker();
    assert(access(still.path,F_OK)!=0&&errno==ENOENT);
    assert(!still_offer()&&!still.retained);
}
static unsigned match(const struct player *v,const char *refs,int ref) {
    idle_worker();
    unsigned n=still_offer();
    if(!n)fprintf(stderr,"empty result: ref=%d pressure=%u probes=%u queued=%d retained=%u\n",ref,pressure,probes,still.queued,still.retained);
    assert(n>0);
    unsigned images=0;assert(usage_pages(&images)==1039&&images==2);
    const char *kind[]={"base","gain","sdr"};
    for(int k=0;k<3;k++) {
        char path[1024];FILE *a=NULL;
        if(k<2){
            snprintf(path,sizeof path,"%s/%s-%u.ppm",still.path,kind[k],n);
            a=fopen(path,"rb");assert(a);
        }
        snprintf(path,sizeof path,"%s/%s-%d.ppm",refs,kind[k],ref);
        FILE *b=fopen(path,"rb");assert(b);
        uint8_t first[16384],second[16384];size_t len,total=0;
        while((len=fread(second,1,sizeof second,b))>0){
            if(a)assert(fread(first,1,len,a)==len&&!memcmp(first,second,len));
            else assert(!memcmp(v->ppm+total,second,len));
            total+=len;
        }
        assert(total==v->ppm_len);
        if(a){assert(fgetc(a)==EOF);fclose(a);}
        fclose(b);
    }
    char path[1024],line[1024];
    snprintf(path,sizeof path,"%s/ready-%u.json",still.path,n);
    FILE *j=fopen(path,"r");assert(j&&fgets(line,sizeof line,j));fclose(j);
    assert(strstr(line,"\"sdr\":\"\",\"sdrVia\":\"B5\"")&&!strstr(line,"sdr-"));
    assert(strstr(line,v->source));
    return n;
}
static void ack(struct player *v,unsigned n){
    char cmd[80];snprintf(cmd,sizeof cmd,"hdr-release %u\n",n);apply_cmd(v,cmd);
}
