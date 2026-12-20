"""Compile the actual capture-side telemetry against the host, with simulated intervals."""
from pathlib import Path
from correlate import audit
import json,subprocess,tempfile
HERE=Path(__file__).resolve().parent
C=r'''
#include "stall.h"
#include <assert.h>
int main(void) {
    stall_reset();
    /* Overflowed take cannot leak into next take. */
    for(int i=0;i<100;i++)stall_write(100,50000000,0,0,90,0);
    assert(stall_save("full",88,1,100,90000000,33554432)==0);
    stall_reset();
    stall_write(100,5000,0,90,90,0);
    stall_write(50000000,737000000,1900000,32780000,1800000,0);
    stall_note(&backlog.b,340000000,740000000,32500000,30000000,3100000,0,0);
    stall_note(&backlog.f,33000000,49000000,0,0,0,3,11);
    stall_note(&backlog.f,559000000,575000000,0,0,0,19,11);
    stall_note(&backlog.f,737000000,753000000,0,0,0,24,11);
    return stall_save("writer-stalls.txt",88,2,100,850000000,33554432);
}
'''
def test():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        subprocess.run(['cc','-std=c11','-Wall','-Werror','-I',HERE,'-x','c','-','-o',d/'check'],input=C,text=True,check=True)
        subprocess.run([d/'check'],cwd=d,check=True)
        assert 'W 100 96' in (d/'full').read_text()
        h=dict(pid=88,clip=2,recording_enable_before_ns=100,recording_disable_after_ns=850000000,committed=3,reserved=3,coverage_partial=False,fps=30)
        events=[dict(native_id=i,arrival_mono_ns=t,prepare_rc=11) for i,t in [(3,33000000),(19,559000000),(24,737000000)]]
        (d/'frames.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in [h]+events))
        (d/'meta.json').write_text(json.dumps(dict(dropped=3,seen=3,fps=30)))
        a=audit(d)
        assert a['complete'] and a['concurrent']==a['slow_writes']==1
        assert [f['concurrent'] for f in a['failures']]==[False,True,False]
        assert not a['failures'][2]['during_write'] and a['failures'][2]['waiting_encoder']
        file=d/'writer-stalls.txt'
        text=file.read_text()
        for altered in (text.replace('88 2 ','88 1 '),text[:-5],text.replace('F 3 3','F 4 3'),text.replace('32780000','99999999')):
            file.write_text(altered)
            try:audit(d)
            except ValueError:continue
            raise AssertionError('wrong or incomplete evidence admitted')
        print('PASS: nonoverlap, full overlap, boundary touch, overflow isolation, PID/clip binding, truncation, queue bounds')
if __name__=='__main__':test()
