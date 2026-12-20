"""PRR display only: retain the single Moonshadow decoder and its Bayer frame.
Moving preview averages an 8x8 footprint. Pause/end use the exact same decoded
buffer with the usual 4x4 footprint, before accepting a new source or command.
"""
from pathlib import Path
import sys,os,shutil,json,subprocess,tempfile
from switch import HERE,one
sys.path.insert(0,str(HERE.parent/'next-20261215'))
from candidate_player import ROOT,app,c,mp,bench,sha
BASE=ROOT/'local-verification/next-20261215/play/overlap-guard'
OUT=ROOT/'local-verification/recovery-20261216/player-motion'
def adapt(s):
    s=one(s,'    int banks;', '    int banks,compact;')
    s=one(s,'        else if (!strcmp(a,"--banks"))','''        else if (!strcmp(a,"--compact-motion"))
            p.compact=1;
        else if (!strcmp(a,"--banks"))''')
    s=one(s,'[--scale 4] [--threads 2]', '[--scale 4] [--compact-motion] [--threads 3]')
    a=s.index('    if (!p->rendering_valid ||')
    b=s.index('    double t3 = now_ms();',a)
    core=s[a:b].replace('p->scale','scale')
    core=one(core,'p->fps == 30))','p->fps == 30 || p->fps == 50))')
    s=s[:a]+'''    int scale = p->compact && p->phase!=PH_PAUSED && idx+1<p->count ? 8 : p->scale;
    if (paint_current(p,meta,scale)) return -1;
'''+s[b:]
    helper='''static int paint_current(struct player *p,struct prr_dec_meta meta,int scale)
{
'''+core+'''    return 0;
}

/* read_next() only reads compressed bytes. The decoder output stays valid on
 * the owner thread until the next decode, which cannot race this command. */
static int show_detail(struct player *p) {
    if (!p->compact || !p->rendering_valid || p->view.scale==p->scale) return 0;
    if (paint_current(p,p->rendering_meta,p->scale))return -1;
    ++p->generation;
    start_write(p);
    join_write(p);
    return atomic_load(&p->publish_error) ? -1 : 0;
}
'''
    marker='static int decode_index(struct player *p, int idx)'
    s=one(s,marker,helper+'\n'+marker)
    s=one(s,'        p->pause_ms = now_ms();','''        p->pause_ms = now_ms();
        if(show_detail(p)){fail(p,"暂停画面更新失败");return;}''')
    s=one(s,'    join_write(p);\n    if(atomic_load(&p->publish_error)) { fail(p,"跳转画面写入失败");',
          '''    join_write(p);
    if(!play && show_detail(p)) {fail(p,"跳转画面更新失败");return 0;}
    if(atomic_load(&p->publish_error)) { fail(p,"跳转画面写入失败");''')
    return s

def build(match=False):
    global OUT
    if match:OUT=OUT.parent/'player-detail'
    src=OUT/'src'
    parent=json.loads((BASE/'receipt.json').read_text())
    assert parent['sha256']==sha(BASE/'x2v_prr_play') and parent['guard'] and parent['pair']
    assert all(sha(BASE/'src'/k)==h for k,h in parent['sources'].items())
    shutil.copytree(BASE/'src',src,dirs_exist_ok=True)
    if match:
        sys.path.insert(0,str(HERE/'audit-hdr'))
        import motion_match
        result_hash=motion_match.adapt(src)
        proof=json.loads((OUT.parent/'audit-hdr/motion-match.json').read_text())
        assert proof['variant_sha256']==result_hash
    f=src/'prr_play.c'
    f.write_text(adapt(f.read_text()))
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(c.OUT/k.lower())
    app.P,app.B=src,OUT
    app.built.clear()
    flags=json.loads((c.OUT/'player/receipt.json').read_text())['flags']
    result=app.build('x2v_prr_play',[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c'],[],flags)
    assert result['needed']==parent['needed'] and result['exports']==parent['exports']
    assert not (set(result['imports'])-set(parent['imports']))
    result.update(installed=False,host_build_only=True,parent_sha256=parent['sha256'],
                  pair=True,cached=False,guard=True,compact=True,matched=match,display_hash=sha(src/'display_shoulder.h'))
    (OUT/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['sha256'],flush=True)
    bench.OUT=OUT;bench.SRC=src
    bench.probe('address,undefined')
if __name__=='__main__':build('--match' in sys.argv)
