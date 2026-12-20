"""Compare stale next-frame seek behavior with the archived player on a real MOV."""
import json,subprocess,tempfile,contextlib,io,re
from pathlib import Path
from candidate_player import OLD,OUT,bench,sha,one,mp,HERE
def seek_demo(product,patched):
    root=product/'src'
    harness=(bench.Q/'test_playback_io.c').read_text()
    prefix=harness.split('    for(mode=0;mode<5;mode++){')[0]
    test=prefix+r"""
    open_clip(&v,argv[1]);
    assert(v.phase==PH_PLAYING && v.index==0 && v.count>40);
    join_read(&v);
    v.ahead_idx=-1;
    v.fps=30.;
    // A missed preview deadline caused read-ahead several frames into
    // the future; the user scrubs back onto the exact frame on screen.
    read_next(&v,0,v.next_ms+185.);
    int late=v.ahead_idx;
    assert(late>1);
    assert(seek_ms(&v,"0",argv[1]));
    int actual=v.ahead_idx;
    printf("prefetched %d after_seek %d\n",late,actual);
#ifdef NEW
    assert(actual==1);
    idx=1;
    v.next_ms=now_ms()-1;
    tick_play(&v);
    assert(v.index==1 && v.skipped==0);
    assert(v.writing);
    idx=2;
    v.fps=.02;
    v.next_ms=now_ms()-1;
    tick_play(&v);
    assert(v.index==2 && v.spare_ppm && v.spare_ppm!=v.ppm);
    apply_cmd(&v,"stop");
    assert(!v.spare_ppm && v.phase==PH_IDLE && !v.writing && !v.reading);
    series=idx=0;
    open_clip(&v,argv[1]);
    v.fps=.02; v.no_spare=1;
    for(idx=1;idx<6;idx++) {
        v.next_ms=now_ms()-1;
        tick_play(&v);
        assert(v.index==idx && !v.spare_ppm && v.phase==PH_PLAYING);
    }
#else
    assert(actual==late);
#endif
    apply_cmd(&v,"stop");
    assert(!v.writing&&!v.reading&&!outstanding);
    free(v.ppm);
    munmap((void *)blob,table.file_size);
    prr_movr_close(&table);
    return 0;
}
"""
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/'check.c').write_text(test)
        subprocess.run(['clang','-std=c11','-D_DARWIN_C_SOURCE','-O1','-g','-DEXPECT_PAIR=1',
            *(['-DNEW'] if patched else []),'-fsanitize=address,undefined','-fno-sanitize-recover=all',
            '-I',root,d/'check.c',root/'prr_movr.c',root/'prr_view.c','-o',d/'verify'],check=True)
        return subprocess.check_output([d/'verify',bench.MOVIE,d],text=True,timeout=30).strip()
def run():
    result={'scope':'On-disk MOV samples, mock decoder, real C scheduling. Not camera display performance.',
            'original':seek_demo(OLD,False)}
    print(result['original'],flush=True)
    a,b=[OUT/k for k in ('overlap','overlap-guard')]
    assert {x.name for x in (a/'src').iterdir() if x.is_file() and sha(x)!=sha(b/'src'/x.name)}=={'display_shoulder.h'}
    for target in [a,b]:
        meta=json.loads((target/'receipt.json').read_text())
        assert sha(target/'x2v_prr_play')==meta['sha256']
        bench.OUT=target;bench.SRC=target/'src'
        report={'hash':meta['sha256'],'seek':seek_demo(target,True)}
        print(target.name,report['seek'],flush=True)
        for method in (['address,undefined','thread'] if target==a else ['address,undefined']):
            stream=io.StringIO()
            with contextlib.redirect_stdout(stream):
                bench.probe(method)
            report[method]=stream.getvalue().strip()
            assert 'PASS byte comparisons=622' in report[method]
            print(report[method],flush=True)
        result[target.name]=report
        (OUT/'report.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':run()
