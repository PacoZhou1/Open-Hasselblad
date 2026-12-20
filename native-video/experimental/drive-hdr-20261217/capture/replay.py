"""Bounded host fault injection, without modelling upstream frame-slot release as certain."""
import tempfile
from receiver import *
from incident import CASE,MOV,PIN as FOOTAGE

def run():
    assert sha(MOV)==FOOTAGE
    dest=OUT/'stall30'
    assert (dest/'resident.c').read_text()==generate()
    info=json.loads((dest/'build.json').read_text())
    assert info['policy']==sha(HERE/'ring.inc') and info['stats']==sha(HERE/'stats.inc')
    q=between(generate(),'static void ring_put(','/* ---------- preview ---------- */')
    # Only add a thread shutdown path, while idle and holding the writer mutex.
    q=once(q,'            from = S.ring_out;', '''            if(S.quit){pthread_mutex_unlock(&S.mu);return NULL;}
            from = S.ring_out;''')
    results=[]
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        d=Path(td)
        old=between((BASE/'resident.c').read_text(),'static void ring_put(','/* ---------- preview ---------- */')
        old=once(old,'            from = S.ring_out;', '''            if(S.quit){pthread_mutex_unlock(&S.mu);return NULL;}
            from = S.ring_out;''')
        # Reuse only the host observation counters, not the new I/O path.
        old=once(old,'        S.ring_out = to;', '        pressure_write(t,now_ns(),from,to);\n        S.ring_out = to;')
        # Same predicate and time accounting for the comparison and the candidate.
        marker='        while (ok && S.mov_open && (S.ring_in'
        ending='        ok = ok && S.mov_open;'
        before=between(old,marker,ending)
        instrumentation=between(q,'        uint64_t blocked=0;',ending)
        assert before.splitlines()[0]+' {' in instrumentation
        old=once(old,before,instrumentation)
        (d/'actual.inc').write_text(old)
        def compile_writer():
            subprocess.run(['clang','-Wall','-Wextra','-Werror','-O2','-g','-std=gnu11',
                '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',d,
                HERE/'replay.c','-o',d/'run'],cwd=d,check=True)
        compile_writer()
        control=json.loads(subprocess.check_output([d/'run',MOV,CASE/'sizes.u32','32','619','0'],timeout=12,cwd=d))
        control['scope']='D2 writer, same counter instrumentation'
        assert control['at_stall_bytes']==30235814 and control['at_stall_written']==6045696
        print('D2',control,flush=True)
        (d/'actual.inc').write_text(q)
        compile_writer()
        for cap,ms,fail in [(32,619,0),(64,619,0),(96,619,0),(112,619,0),
                            (128,619,0),(128,619,1),(128,800,0)]:
            row=json.loads(subprocess.check_output([d/'run',MOV,CASE/'sizes.u32',str(cap),str(ms),str(fail)],
                timeout=12,cwd=d))
            assert row['largest_call']<=8*2**20 and row['direct']==1-fail
            assert row['stalled_offset']==6045696 and row['write_ms']>=ms
            results.append(row)
            print(cap,ms,fail,row['wait_ms'],row['pending_at_arrival'],row['peak_bytes'],flush=True)
    assert results[0]['blocked']>0 and results[0]['at_stall_bytes']==30235814 and results[0]['at_stall_written']==6045696
    assert all(not r['blocked'] for r in results[4:6])
    assert results[-1]['blocked']>0
    (OUT/'replay.json').write_text(json.dumps(dict(clip=FOOTAGE,receiver=info['source'],control=control,tests=results),indent=2)+'\n')
if __name__=='__main__':run()
