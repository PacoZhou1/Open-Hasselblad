"""Real G50 ring selection, retry, wrap and error paths with simulated system conditions."""
import sys, tempfile, json, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'transition-20261214'))
import test_ring as rt
E=HERE.parents[2]/'local-verification/recovery-20261216'
def check():
    d=E/'receivers/50-budget'
    receipt=json.loads((d/'receipt.json').read_text())
    assert rt.sha(d/'resident.c')==receipt['source'] and rt.sha(d/'ring.inc')==receipt['ring_sha']
    test=rt.MAIN[:rt.MAIN.index('int main(void)')]+r'''int main(void){
        const char *ok="MemAvailable: 318120 kB\n";
        assert(allocate_ring(NULL,0)==EINVAL);
        check(ok,0,0,0,32,1,1);
        check(NULL,1,0,0,32,1,1);
        check("MemAvailable: 245759 kB\n",1,0,0,32,1,1);
        check("MemAvailable: 245760 kB\n",1,0,0,48,1,1);
        check("MemAvailable: 262144 kB\n",1,0,0,64,1,1);
        check("MemAvailable: 278527 kB\n",1,0,0,64,1,1);
        check("MemAvailable: 278528 kB\n",1,0,0,80,1,1);
        check("MemAvailable: 400000 B\n",1,0,0,32,1,1);
        check("MemAvailable: 4294967296 kB\n",1,0,0,32,1,1);
        check(ok,1,1,0,64,2,1);
        check(ok,1,0,1,64,2,2);
        check(ok,1,0,2,32,4,4);
        check(ok,1,2,0,0,4,0);
        check(ok,1,0,0,80,1,1);
        printf("%u cases: wrap, short writes, EINTR, ENOSPC, EIO and fallback passed\n",cases);
        return 0;
    }'''
    with tempfile.TemporaryDirectory()as td:
        path=Path(td)
        (path/'test.c').write_text(rt.STUB.replace('n==(64u<<20)','n==(80u<<20)')+rt.extract(d)+test)
        subprocess.run(['clang','-std=gnu11','-Wall','-Wextra','-Werror','-O1','-g',
            '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',d,'test.c','-o','check'],cwd=td,check=True)
        result=subprocess.check_output(['./check'],cwd=td,text=True).strip()
    (E/'budget.json').write_text(json.dumps(dict(policy=receipt['ring_sha'],source=receipt['source'],scope='simulated',result=result),indent=2))
    print(result)
if __name__=='__main__':check()
