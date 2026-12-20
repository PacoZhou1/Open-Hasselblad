"""Render next frame while publishing its predecessor, from archived stream4.
The actual frame clock, format, viewfinder and correction math are unchanged."""
from pathlib import Path
import sys,os,json,shutil,subprocess,hashlib,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PLAY=HERE.parent/'preview-player-20261214'
sys.path.insert(0,str(PLAY))
import make_player as mp
import check as bench
from make_player import sha,app,one,c
OLD=ROOT/'local-verification/remaining-20261214/play/stream4'
OUT=ROOT/'local-verification/next-20261215/play'
def adapt(s):
    s=one(s,'    uint8_t *ppm;','''    uint8_t *ppm, *spare_ppm;
    int no_spare;''')
    s=one(s,'    p->rendering_valid=0;','''    p->rendering_valid=0;
    free(p->spare_ppm);
    p->spare_ppm=NULL;
    p->no_spare=0;''')
    s=one(s,'static int dump_files(const struct player *p)\n{',
              (HERE/'frame_overlap.inc').read_text()+'\nstatic int dump_files(const struct player *p)\n{')
    s=one(s,'''    join_write(p);
    if (atomic_load(&p->publish_error)) return -1;
    if (frame_buffer(p, p->view.out_w, p->view.out_h))
        return -1;
    render(p);''','''    int surface=next_surface(p);
    if(surface<0)return -1;
    render(p);''')
    s=one(s,'    double t3 = now_ms();\n    p->generation++;','''    commit_surface(p,surface);
    if(atomic_load(&p->publish_error))return -1;
    double t3 = now_ms();
    p->generation++;''')
    # Seeking resets the clock even if the user landed on the currently
    # displayed frame. A predicted skip from the old clock is stale.
    s=one(s,'    if (wanted!=p->index && decode_index(p,wanted)) {','''    if(wanted==p->index && p->ahead_idx>wanted+1) {
        join_read(p);
        p->ahead_idx=-1;
        start_read(p,wanted+1);
    }
    if (wanted!=p->index && decode_index(p,wanted)) {''')
    return s
def build(guard):
    item=OUT/('overlap-guard' if guard else 'overlap')
    source=item/'src'
    doc=json.loads((OLD/'receipt.json').read_text())
    assert doc['sha256']==sha(OLD/'x2v_prr_play')=='d65c3e0b40f6aeeadd870ad6f58b8433d01582a8969993ba678e15cbc4ed1445'
    assert all(sha(OLD/'src'/k)==h for k,h in doc['sources'].items())
    shutil.copytree(OLD/'src',source,dirs_exist_ok=True)
    play=source/'prr_play.c'
    play.write_text(adapt(play.read_text()))
    if guard:
        revised=OLD.parent/'pool-guard'/'src/display_shoulder.h'
        expected=ROOT/'local-verification/dr-curve-20261214/offline-display/room/evidence-guard-src/display_shoulder.h'
        assert sha(expected)==sha(revised)
        shutil.copyfile(revised,source/revised.name)
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(c.OUT/k.lower())
    app.P,app.B=source,item
    app.built.clear()
    flags=json.loads((c.OUT/'player/receipt.json').read_text())['flags']
    result=app.build('x2v_prr_play',[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c'],[],flags)
    assert result['needed']==doc['needed'] and result['exports']==doc['exports']
    diff=set(result['imports'])-set(doc['imports'])
    assert not diff,diff
    result.update(installed=False,host_build_only=True,parent_sha256=doc['sha256'],
                  pair=True,cached=False,guard=guard,display_hash=sha(source/'display_shoulder.h'))
    (item/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print(item.name,result['sha256'][:12],flush=True)
    bench.OUT=item;bench.SRC=source
    for mode in (['address,undefined'] if guard else ['address,undefined','thread']):
        bench.probe(mode)
    return item
def run():
    a=build(False);b=build(True)
    diff={p.name for p in (a/'src').iterdir() if p.is_file() and sha(p)!=sha(b/'src'/p.name)}
    assert diff=={'display_shoulder.h'},diff
    print('Only shoulder differs, unchanged decoder and display DPC.')
if __name__=='__main__':run()
