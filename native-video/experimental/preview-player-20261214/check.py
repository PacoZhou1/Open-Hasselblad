"""Real MOV samples and the complete player state machine; decode hardware is mocked."""
from make_player import HERE,ROOT,OUT,SRC,Q,one,subprocess,sha,json,sys
import tempfile
from pathlib import Path
MOVIE=ROOT/'local-verification/full50-20261214/ticketics/X2V_PRR_20261214_081856.mov'

def probe(san):
    receipt=json.loads((OUT/'receipt.json').read_text())
    assert receipt['host_build_only'] and receipt['pair'] and not receipt['cached']
    assert all(sha(SRC/f)==h for f,h in receipt['sources'].items())
    source=(Q/'test_playback_io.c').read_text()
    source=one(source,'.threads=1','.threads=3')
    source=one(source,'assert(v.phase==PH_ENDED&&!v.skipped);',r'''assert(v.phase==PH_ENDED&&!v.skipped);
            v.fps=30;v.duration=(double)v.count/30;
            int count=v.count;
            char body[1024];
            snprintf(body,sizeof body,"seek 50 %s\n",argv[1]);
            idx=1;apply_cmd(&v,body);
            assert(v.phase==PH_PAUSED && v.index==idx);
            int gen=v.generation;
            apply_cmd(&v,"seek 2500 /another/movie.mov\n");
            assert(v.index==1 && v.generation==gen);
            assert(!seek_ms(&v,"-10",argv[1]));
            assert(!seek_ms(&v,"999999999999999999",argv[1]));
            assert(!seek_ms(&v,"40ms",argv[1]));
            for(int i=0;i<20;i++) {
                unsigned t=(i*71u)%4000u;
                snprintf(body,sizeof body,"seek %u %s\n",t,argv[1]);
                idx=(int)(t*30/1000);apply_cmd(&v,body);
                assert(v.phase==PH_PAUSED && v.index==idx);
                assert(atomic_load(&v.published)==v.generation);
            }
            apply_cmd(&v,"resume");
            idx=count-1;assert(seek_ms(&v,"86400000",argv[1]));
            assert(v.phase==PH_PLAYING && v.index==idx);
            idx=0;assert(seek_ms(&v,"0",argv[1]));
            assert(v.phase==PH_PLAYING && v.position==0);
            apply_cmd(&v,"pause");
            idx=210;assert(seek_ms(&v,"7000",argv[1]));
            assert(v.phase==PH_PAUSED && v.index==idx);''')
    source=one(source,'assert(v.phase==PH_IDLE&&!outstanding&&!v.reading&&!v.writing);','''assert(v.phase==PH_IDLE&&!outstanding&&!v.reading&&!v.writing);
        assert(!v.rendering_valid&&!v.writer.live&&!v.reader.live);
        for(int j=0;j<7;++j)assert(!v.draw[j].live);''')
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        (d/'verify.c').write_text(source)
        subprocess.run(['clang','-std=c11','-D_DARWIN_C_SOURCE','-O1','-g','-DEXPECT_PAIR=1',
          '-fsanitize='+san,'-fno-sanitize-recover=all','-I',SRC,d/'verify.c',
          SRC/'prr_movr.c',SRC/'prr_view.c','-o',d/'verify'],check=True)
        p=subprocess.run([d/'verify',MOVIE,d],text=True,capture_output=True)
        if p.returncode:print(p.stderr[-1500:],file=sys.stderr);p.check_returncode()
        print(san,p.stdout.strip(),flush=True)
if __name__=='__main__':
    for item in (sys.argv[1:] or ['address,undefined','thread']):probe(item)
