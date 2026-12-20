    if (close(fd) || rename(tmp, path)) return -1;
    if (!p->banks) return 0;
    /* The play thread joins this writer before changing source, generation
     * or RGB bytes. Use only the player's private tmpfs directory. */
    char serial[640];
    int n=snprintf(serial,sizeof serial,"%d\n%s\n",p->generation,p->source);
    if(n<=0 || n>=(int)sizeof serial)return -1;
    snprintf(tmp,sizeof tmp,"%s/serial.tmp",p->dir);
    snprintf(path,sizeof path,"%s/serial",p->dir);
    fd=open(tmp,O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC,0644);
    if(fd<0)return -1;
    int bad=write_all(fd,serial,(size_t)n);
    if(close(fd)||bad)return -1;
    return rename(tmp,path);
