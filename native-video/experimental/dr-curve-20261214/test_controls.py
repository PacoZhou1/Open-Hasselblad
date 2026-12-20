"""Pure host test: give handle_client the same QML command at every possible recv split."""
from candidate import PLAYER,HERE,OUT,check
from pathlib import Path
import subprocess,tempfile
def exercise(src,old=False):
    # Interpose the in-process reader and response sink; no listener or device.
    text=src[src.index('static void handle_client('):src.index('    if (!strncmp(req, "GET /state"')]
    text=text.replace('recv(','feed(').replace('select(','ready(')
    if not old:text='#include "cmd_stream.h"\n'+text
    code="""
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <errno.h>
struct player {int pass;};
static size_t offset,split,total;
static char data[600],record[600];
static int ack;
static ssize_t feed(int fd,void *out,size_t size,int flags) {
    size_t n=(offset<split?split:total)-offset;
    if(n>size)n=size;
    memcpy(out,data+offset,n);
    offset+=n;
    return (ssize_t)n;
}
static void apply_cmd(struct player *p,const char *body){strcpy(record,body);}
static int write_http(int fd,int rc,const char *mime,const char *body,size_t z){return ack=rc;}
static double now_ms(void){return 100.;}
static int ready(int n,fd_set *r,fd_set *w,fd_set *ex,struct timeval *tv){return offset<total;}
#define recv feed
#define select ready
"""+text+r"""
}
int main(void) {
    struct player p={0};
    const char *commands[]={"open /mnt/media_rw/ssd/X2V_RAW/test.mov\n","pause\n","resume\n","stop\n"};
    int failures=0,cases=0;
    for(unsigned i=0;i<4;i++) {
        const char *body=commands[i];
        total=snprintf(data,sizeof data,"POST /cmd HTTP/1.1\r\nHost: localhost\r\n%s: %zu\r\nConnection: close\r\n\r\n%s",
                       i&1?"content-length":"Content-Length",strlen(body),body);
        for(split=1;split<=total;split++){
            offset=0;ack=0;record[0]=0;
            handle_client(&p,7);
            if(ack!=200||strcmp(record,body))failures++;
            cases++;
        }
    }
    printf("splits %d wrong %d\n",cases,failures);
    return failures ? 1 : 0;
}
"""
    with tempfile.TemporaryDirectory() as tmp:
        c=Path(tmp)/'cmd.c'
        c.write_text(code)
        exe=Path(tmp)/'run'
        subprocess.run(['clang','-std=c11','-O2','-I',str(HERE),'-fsanitize=address,undefined',str(c),'-o',str(exe)],check=True)
        r=subprocess.run([exe],capture_output=True,text=True)
        print('previous' if old else 'candidate',r.stdout.strip(),r.stderr[:180])
        check(r.returncode==(1 if old else 0),'unexpected result')
if __name__=='__main__':
    exercise((PLAYER/'src/prr_play.c').read_text(),True)
    if (HERE/'cmd_stream.h').exists():
        from candidate import player_source
        exercise(player_source())
