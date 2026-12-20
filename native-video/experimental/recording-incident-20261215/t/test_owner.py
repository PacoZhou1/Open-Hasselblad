"""Exercise inherited environment and exec. Loads no camera code on the host."""
from pathlib import Path
import tempfile,subprocess,os,sys
HERE=Path(__file__).resolve().parent
HARNESS=r'''
#include "owner.h"
#include <assert.h>
#include <sys/wait.h>
static void status(const char *s) {
    FILE *f=fopen("status","w"); assert(f); fprintf(f,"%s\n",s);assert(!fclose(f));
}
int main(int argc,char **argv) {
    assert(argc==2);
    if(!strcmp(argv[1],"helper")) {
        if(x2v_capture_owner())status("error seq=0");
        return 0;
    }
    assert(getenv("X2V_CAPTURE_OWNER"));
    status("idle seq=1");
    if(!strcmp(argv[1],"negative")) {
        assert(!x2v_capture_owner() && getenv("LD_PRELOAD"));
        return 0;
    }
    /* Shell assigned its own pid before exec. An unrelated helper inheriting
       even the *entire* pre-isolation environment cannot initialise. */
    for(int i=0;i<2;i++) {
        pid_t p=fork();assert(p>=0);
        if(!p){
            if(i && getenv("LD_PRELOAD"))_exit(55);
            execl(argv[0],argv[0],"helper",NULL);_exit(20);
        }
        int st;assert(waitpid(p,&st,0)==p && WIFEXITED(st) && WEXITSTATUS(st)==0);
        if(!i) {
            assert(x2v_capture_owner());
            assert(!getenv("LD_PRELOAD") && !getenv("X2V_CAPTURE_OWNER"));
            assert(!x2v_capture_owner());
        }
    }
    return 0;
}
'''
def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        exe=p/'check'
        subprocess.run(['cc','-Wall','-Wextra','-Werror','-std=gnu11','-I',HERE,'-x','c','-','-o',exe],
                       cwd=d,text=True,input=HARNESS,check=True)
        for pid,libs,mode in [('$$','session','main'),('999999999','session','negative'),
                              ('$$','foreign','negative'),('0','session','negative'),('','session','negative')]:
            r=f'X2V_CAPTURE_OWNER={pid} X2V_SESSION_LIBS={libs} LD_PRELOAD=session exec "$1" "$2"'
            subprocess.run(['/bin/sh','-c',r,'test',exe,mode],cwd=d,check=True,timeout=4)
            assert (p/'status').read_text()=='idle seq=1\n'
    print("PASS owner+exec, helper before/after scrub, mismatch PID/list, missing or zero PID")
if __name__=='__main__':main()
