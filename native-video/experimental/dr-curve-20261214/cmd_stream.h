/* The app sends plain commands over a loopback connection, one per request.
 * A recv returning the HTTP header is not evidence that the command arrived.
 * Handle both the UI's Content-Length and the original line-terminated form. */
#ifndef X2V_CMD_STREAM
#define X2V_CMD_STREAM
static int x2v_is_length(const char *s) {
    static const char key[]="content-length:";
    for (size_t k=0;k<sizeof key-1;k++){
        if (!s[k]) return 0;
        char ch=s[k];
        if(ch>='A' && ch<='Z')ch=(char)(ch+32);
        if(ch!=key[k])return 0;
    }
    return 1;
}
static char *x2v_request(int fd,char *req,size_t cap) {
    size_t n=0;
    double end=now_ms()+100.;
    if(fd<0||fd>=FD_SETSIZE)return NULL;
    while(n+1<cap) {
        double left=end-now_ms();
        if(left<=0.)return NULL;
        fd_set r;
        FD_ZERO(&r); FD_SET(fd,&r);
        struct timeval tv={.tv_sec=0,.tv_usec=(long)(left*1000)};
        if(select(fd+1,&r,NULL,NULL,&tv)!=1)return NULL;
        ssize_t size=recv(fd,req+n,cap-n-1,0);
        if(size<=0)return NULL;
        n+=(size_t)size;
        req[n]=0;
        char *last=strstr(req,"\r\n\r\n");
        if(!last)continue;
        char *body=last+4;
        if(strncmp(req,"POST /cmd ",10))return body;
        size_t have=n-(size_t)(body-req);
        int length=-1;
        for (char *p=req;p<last;) {
            char *next=strstr(p,"\r\n");
            if(!next||next>last)return NULL;
            if(x2v_is_length(p)){
                if(length>=0)return NULL;
                p+=15;
                while(p<next && (*p==' '||*p=='\t'))++p;
                length=0;
                while(p<next && *p>='0' && *p<='9'){
                    length=length*10+*p++-'0';
                    if(length>=(int)cap)return NULL;
                }
                while (p<next&&(*p==' '||*p=='\t'))++p;
                if(p!=next||!length)return NULL;
            }
            p=next+2;
        }
        if(length<0){
            if(have&&body[have-1]=='\n')return body;
        } else if(have>=(size_t)length){
            body[length]=0;
            return body;
        }
    }
    return NULL;
}
#endif
