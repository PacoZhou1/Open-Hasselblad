"""Real MOV sample reads; decoder stub supplies exact dimensions, no camera."""
import tempfile,subprocess,json
from pathlib import Path
from compact import OUT,bench,sha,one
import sys
if '--match' in sys.argv:OUT=OUT.parent/'player-detail'
C=r'''    v.compact=1;v.banks=1;v.threads=3;idx=mode=0;
    open_clip(&v,argv[1]);
    assert(v.phase==PH_PLAYING&&v.index==0&&v.count>5);
    assert(v.out_w==486&&v.out_h==364);
    int seen=checked;
    void *f=v.dec.fbuf;
    v.fps=30;
    apply_cmd(&v,"pause");
    assert(v.phase==PH_PAUSED&&v.index==0&&v.out_w==972&&v.out_h==728);
    assert(v.dec.fbuf==f && seen==checked && !v.writing);
    assert(!seek_ms(&v,"125","another.mov")&&checked==seen);
    idx=3;assert(seek_ms(&v,"100",argv[1]) && v.index==3 && v.out_w==972);
    assert(v.dec.fbuf==f && checked==seen+1);
    apply_cmd(&v,"resume");
    v.fps=.01;v.next_ms=now_ms()-1;idx=4;tick_play(&v);
    assert(v.index==4&&v.out_w==486&&v.dec.fbuf==f);
    apply_cmd(&v,"pause");
    assert(v.out_w==972&&v.index==4);
    v.fps=30;idx=v.count-1;assert(seek_ms(&v,"86400000",argv[1]));
    assert(v.index==idx && v.out_w==972);apply_cmd(&v,"resume");
    v.next_ms=now_ms()-1;tick_play(&v);
    assert(v.phase==PH_ENDED&&v.out_w==972);
    idx=0;assert(seek_ms(&v,"0",argv[1])&&v.index==0&&v.out_w==972);
    apply_cmd(&v,"stop");
    assert(!v.reading&&!v.writing&&!outstanding&&v.phase==PH_IDLE);
    free(v.ppm);munmap((void*)blob,table.file_size);prr_movr_close(&table);
    puts("motion/full detail, pause, seek, resume, end and cleanup passed");return 0;
}
'''
def run():
    root=OUT/'src'
    code=(bench.Q/'test_playback_io.c').read_text().split('    for(mode=0;mode<5;mode++){')[0]+C
    code=one(code,'PRR_DHDR_WIDTH,64','PRR_DHDR_WIDTH,3888')
    code=one(code,'PRR_DHDR_HEIGHT,48','PRR_DHDR_HEIGHT,2912')
    report={'source':sha(root/'prr_play.c'),'mock':True}
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/'check.c').write_text(code)
        for mode in ('address,undefined','thread'):
            subprocess.run(['clang','-std=c11','-D_DARWIN_C_SOURCE','-O1','-g','-DEXPECT_PAIR=1',
                '-fsanitize='+mode,'-fno-sanitize-recover=all',
                '-I',root,d/'check.c',root/'prr_movr.c',root/'prr_view.c','-o',d/'verify'],check=True)
            report[mode]=subprocess.check_output([d/'verify',bench.MOVIE,d],text=True,timeout=45).strip()
            print(mode,report[mode],flush=True)
    (OUT/'checks.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':run()
