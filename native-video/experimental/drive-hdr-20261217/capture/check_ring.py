"""Boundary cases and exact receiver code on a host with sanitizers."""
import sys,tempfile,subprocess,json
from pathlib import Path
from receiver import HERE,OUT,ROOT,sha,generate
sys.path.insert(0,str(HERE.parents[1]/'transition-20261214'))
import test_ring as rt

def run():
    d=OUT/'stall30'
    assert generate()==(d/'resident.c').read_text()
    assert sha(d/'ring.inc')==sha(HERE/'ring.inc')
    stub=rt.STUB.replace('n==(64u<<20)','n==(128u<<20)')
    test=rt.MAIN[:rt.MAIN.index('int main(void)')]+r'''
int main(void){
    const char *ok="MemAvailable: 344064 kB\n";
    assert(allocate_ring(NULL,0)==EINVAL);
    check(ok,0,0,0,32,1,1);
    check(NULL,1,0,0,32,1,1);
    check("MemAvailable: 212991 kB\n",1,0,0,32,1,1);
    check("MemAvailable: 307372 kB\n",1,0,0,128,1,1);
    check("MemAvailable: 294911 kB\n",1,0,0,112,1,1);
    check("MemAvailable: 278527 kB\n",1,0,0,96,1,1);
    for (int mb=48;mb<=128;mb+=16) {
        char line[64];
        snprintf(line,sizeof line,"MemAvailable: %d kB\n",(160+mb)*1024);
        check(line,1,0,0,mb,1,1);
        snprintf(line,sizeof line,"MemAvailable: %d kB\n",(160+mb)*1024-1);
        check(line,1,0,0,mb-16,1,1);
    }
    check("MemAvailable: 400000 B\n",1,0,0,32,1,1);
    check("MemAvailable: 4294967296 kB\n",1,0,0,32,1,1);
    check(ok,1,1,0,112,2,1);
    check(ok,1,0,1,112,2,2);
    check(ok,1,0,2,32,7,7);
    check(ok,1,2,0,0,7,0);
    printf("PASS: %u policies; wraparound, partial writes, EINTR, EIO, ENOSPC\n",cases);
    return 0;
}
'''
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        p=Path(td)
        (p/'test.c').write_text(stub+rt.extract(d)+test)
        subprocess.run(['clang','-std=gnu11','-Wall','-Wextra','-Werror','-O1','-g',
            '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',d,'test.c','-o','check'],cwd=p,check=True)
        msg=subprocess.check_output(['./check'],text=True,cwd=p)
    (OUT/'boundary.json').write_text(json.dumps(dict(result=msg,policy=sha(d/'ring.inc'),resident=sha(d/'resident.c')),indent=2))
    print(msg)
if __name__=='__main__':run()
