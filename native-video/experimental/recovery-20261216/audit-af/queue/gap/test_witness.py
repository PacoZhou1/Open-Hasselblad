"""Host stress of the bounded timing collector and parser; not device performance."""
import json
import os
import tempfile
import subprocess
from pathlib import Path
from candidate import HERE,OUT
from read_witness import parse,analyze


def trial(mode):
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        p=Path(td)
        env=dict(os.environ,TMPDIR=td,CLANG_MODULE_CACHE_PATH=str(p/'cache'))
        cc=['cc','-std=c11','-D_DARWIN_C_SOURCE','-Wall','-Wextra','-Werror',
            '-O2','-pthread','-fsanitize='+mode,str(HERE/'host.c'),'-o','test']
        subprocess.run(cc,cwd=p,env=env,check=True,timeout=25)
        res=subprocess.run(['./test'],cwd=p,env=env,check=True,timeout=12,capture_output=True)
        assert all(x not in res.stderr for x in [b'ERROR:',b'runtime error:',b'ThreadSanitizer:'])
        head=dict(pid=int(res.stdout),clip=1,clip_begin_mono_ns=1989000000,reserved=4,overflow=0)
        rows=[head]+[dict(callback_index=i,native_id=k,commit=1,source_us=20000*(k-2717),
            arrival_mono_ns=t,own_end_mono_ns=t+10000000)
            for i,(k,t) in enumerate([(2718,1990000000),(2719,2150000000),(2720,2161000000),(2726,2172000000)])]
        (p/'frames.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in rows))
        (p/'g50-external.txt').write_bytes((p/'one').read_bytes())
        q=analyze(p)
        assert q['complete'] and q['total_events']==4
        gap,=q['outside']
        assert gap['later_holes']==[[2720,2726]] and gap['gap_ms']==150
        raw,colour,disk=gap['overlap']
        assert raw['same_thread'] and raw['cpu_ms']==1 and not colour['same_thread']
        assert disk['overlap_ms']==30 and not disk['same_thread']
        assert not parse(p/'pending',head)['complete']
        try:
            parse(p/'one',dict(head,clip=2))
        except AssertionError: pass
        else: raise AssertionError('stale witness')
        second=parse(p/'two',dict(head,clip=2,clip_begin_mono_ns=2300000000))
        assert second['complete'] and not second['events']
        over=parse(p/'overflow',dict(head,clip=3,clip_begin_mono_ns=6000000000))
        assert not over['complete'] and over['overflow']==113 and len(over['events'])==127
        return dict(mode=mode,mock_ms=gap['gap_ms'],published_event_count=q['total_events'],
                    concurrent_overflow=over['overflow'],late_clip_filtered=True,pending_rejected=True)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    results=[trial(m) for m in ['address,undefined','thread']]
    (OUT/'host-check.json').write_text(json.dumps(results,indent=2)+'\n')
    print(results)
