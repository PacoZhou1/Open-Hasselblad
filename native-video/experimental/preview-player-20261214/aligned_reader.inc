/* Tiny per-open read staging area. The reader is joined before every
 * seek, close and decode handoff. Never submit padded bytes to the codec.
 * No global filesystem, readahead or block device parameters are changed. */
static void try_aligned_open(struct prr_movr *r,const char *path,const struct stat *expected)
{
    uint32_t max=prr_movr_max_size(r);
    if(!max || max>(12u<<20) || !S_ISREG(expected->st_mode))return;
    int extra=0;
#ifdef X2V_ANDROID
    extra=O_DIRECT;
#endif
    int fd=open(path,O_RDONLY|O_CLOEXEC|extra);
    if(fd<0)return;
    struct stat info;
    if(fstat(fd,&info) || info.st_dev!=expected->st_dev || info.st_ino!=expected->st_ino ||
       info.st_size!=expected->st_size || !S_ISREG(info.st_mode)) { close(fd);return; }
    uint32_t cap=(max+8190u)&~4095u;
    void *ptr=NULL;
    if(posix_memalign(&ptr,4096,cap) || !ptr){close(fd);return;}
    r->dma=ptr;
    r->dma_cap=cap;
    r->dma_fd=fd;
}

static int read_aligned_sample(const struct prr_movr *r,uint32_t i,void *buf)
{
    uint64_t begin=r->offsets[i],size=r->sizes[i];
    uint64_t offset=begin & ~4095ull;
    uint32_t delta=(uint32_t)(begin-offset);
    uint64_t length=(delta+size+4095ull)&~4095ull;
    if(!r->dma || !length || length>r->dma_cap || begin>r->file_size || size>r->file_size-begin)
        return 0;
    ssize_t n=pread(r->dma_fd,r->dma,(size_t)length,(off_t)offset);
    if(n<0 || (uint64_t)n<size+delta) return 0;
    memcpy(buf,(uint8_t*)r->dma+delta,(size_t)size);
    return 1;
}
