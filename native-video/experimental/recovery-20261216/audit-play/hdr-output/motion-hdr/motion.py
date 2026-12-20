"""Isolated C6 motion pair experiment. No installation or device access."""
import hashlib,importlib.util,json,os,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[5]
LOCAL=ROOT/'local-verification'
OUT=LOCAL/'recovery-20261216/audit-play/hdr-output/motion-hdr'
STAGE=OUT/'src'
TIGHT=OUT.parent/'still-player-tight'
C6=LOCAL/'recovery-20261216/20261216c6/release'
OUT.mkdir(exist_ok=True,parents=True)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def one(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected C6 source anchor: "+a)
    return s.replace(a,b)
def render(s):
    # Keep the stock 4x and 8x entrypoint intact. The second entrypoint is
    # generated from the exact same code with P3 taps before the SDR shoulder.
    high=s[s.index('static inline void match_near_top8('):s.index('#endif\n\n/* Playback only')]
    shoulder=(STAGE/'display_shoulder.h').read_text()
    derive=shoulder[shoulder.index('static inline void dr_shoulder_neon('):].split('#endif')[0]
    derive=one(derive,'dr_shoulder_neon(float32x4_t rgb[3], const float32x4_t sums[4])',
                         'm_shoulder4(float32x4_t rgb[3], const float32x4_t sums[4],float32x4_t *fade)')
    marker='        const float32x4_t white='
    derive=one(derive,marker,'        *fade=t;\n'+marker)
    high=derive+one(high,'    dr_shoulder_neon(ch,q);','''    float32x4_t original[3]={ch[0],ch[1],ch[2]},fade=vdupq_n_f32(0.f);
    m_shoulder4(ch,q,&fade);
    m_highlight(v,dst,original,fade);''')
    groups=s[s.index('static int rows8_neon('):s.index('#define PV4_AHEAD')]
    groups=one(groups,'        dr_shoulder_neon(ch,q4);','        m_group(v,o,ch);\n        dr_shoulder_neon(ch,q4);')
    rows=s[s.index('void prr_view_rows('):]
    rows=one(rows,'            dr_shoulder_scalar(rgb_out,acc,norm);',
       '''            float p3[3];m_p3(rgb_out,p3);
            m_store(v,o,p3[0],p3[1],p3[2]);
            dr_shoulder_scalar(rgb_out,acc,norm);''')
    extra=(high+groups+rows).replace('match_near_top8','m_top8').replace(
        'rows8_neon','m_rows8').replace('prr_view_rows','x2v_motion_rows')
    return s+'\n#if defined(__aarch64__)\n'+(HERE/'motion_pixels.inc').read_text()+'\n'+extra+'\n#endif\n'
def stage_pixels():
    info=json.loads((TIGHT/'receipt.json').read_text())
    assert info['static_pairs']==1 and not info['sdr_copy']
    assert all(sha(TIGHT/'src'/k)==v for k,v in info['sources'].items())
    STAGE.mkdir(exist_ok=True,parents=True)
    for f in (TIGHT/'src').iterdir():
        if f.is_file():shutil.copyfile(f,STAGE/f.name)
    p=STAGE/'prr_view.h'
    s=one(p.read_text(),'    uint8_t lut[4096];','    uint8_t lut[4096];\n    uint8_t *motion_rgb,*motion_base,*motion_gain;')
    s=one(s,'#endif','''void x2v_motion_tables(void);
void x2v_motion_rows(const struct prr_view *,const uint16_t *,int,uint8_t *,int,int);
#endif''')
    p.write_text(s)
    p=STAGE/'prr_view.c';p.write_text(render(p.read_text()))
    p=STAGE/'display_dpc.h'
    p.write_text(one(p.read_text(),'        prr_view_rows(&view,tile,',
        '        (v->motion_base?x2v_motion_rows:prr_view_rows)(&view,tile,'))
    return info

def workers(s):
    return s.replace('prr_view_rows(j->v,','(j->v->motion_base?x2v_motion_rows:prr_view_rows)(j->v,').replace(
                     'prr_view_rows(j.v,','(j.v->motion_base?x2v_motion_rows:prr_view_rows)(j.v,')

def surface(s):
    a=s.index('                var rows=text.split(')
    b=s.index('            });',a)
    s=s[:a]+'                root.acceptMotionSerial(text);\n'+s[b:]
    mark='    signal hdrPair(var snapshot)'
    s=one(s,mark,mark+'\n'+(HERE/'MotionSignal.inc').read_text())
    s=one(s,'        delete hdrOwned[serial];','''        var moving=hdrOwned[serial]==="motion";
        delete hdrOwned[serial];
        if(moving) {
            if(hdrOffered===serial)hdrOffered=0;
            motionWatermark();return;
        }''')
    s=one(s,'    function checkHdrChange(st) {','''    function checkHdrChange(st) {
        if(hdrOwned[hdrOffered]==="motion" && st.phase==="playing" && st.source===activeSource)return;''')
    return one(s,'post(command, "open " + command.source,','post(command, (motionEnabled ? "open-hdr " : "open ") + command.source,')

def main(s):
    return one(s,'        id: rgbSurface\n','        id: rgbSurface\n        motionEnabled:root.hdrTrial\n')

def player(s):
    s=workers(s)
    mark='/* A shared cursor is scoped to exactly one decoded frame.'
    s=one(s,mark,(HERE/'motion_transport.inc').read_text()+'\n'+mark)
    s=one(s,'    join_write(p);\n    x2v_worker_close(&p->reader);',
           '    join_write(p);\n    m_close();\n    x2v_worker_close(&p->reader);')
    s=one(s,'    if(surface<0)return -1;\n    render(p);',
        '''    if(surface<0)return -1;
    struct m_buffer *target=NULL;
    if(motion.active && m_eligible(p,&meta)) target=&motion.pool[(p->generation+1)&1];
    p->view.motion_rgb=target?p->rgb:NULL;
    p->view.motion_base=target?target->base:NULL;
    p->view.motion_gain=target?target->gain:NULL;
    render(p);''')
    s=one(s,'    commit_surface(p,surface);',
        '''    commit_surface(p,surface);
    if(motion.active){
        if(scale!=8)m_flush();
        motion.posted=target;
        motion.ticket=target?++still.seq:0;
    }''')
    s=one(s,'    start_write(p);\n    p->index = idx;',
           '    if(motion.active)motion.index=(unsigned)idx;\n    start_write(p);\n    p->index = idx;')
    mark='    if(n<=0 || n>=(int)sizeof serial)return -1;'
    s=one(s,mark,mark+'''
    if(motion.active&&p->out_w==486&&p->out_h==364){
        int ext=m_notice(serial+n,sizeof serial-(size_t)n);
        if(ext>0&&(size_t)ext<sizeof serial-(size_t)n)n+=ext;
    }''')
    s=one(s,'    p->dec_open = 1;','    p->dec_open = 1;\n    m_open(p);')
    s=one(s,'    if (!strcmp(op, "open") && src[0])\n        open_clip(p, src);',
        '''    if (!strcmp(op,"motion-off")) {
        if(motion.active){join_write(p);m_close();}
        return;
    }
    if ((!strcmp(op,"open") || !strcmp(op,"open-hdr")) && src[0]) {
        motion.want=!strcmp(op,"open-hdr");
        open_clip(p,src);motion.want=0;
    }''')
    s=one(s,'        else if (!strcmp(a,"--compact-motion"))',
           '        else if (!strcmp(a,"--hdr-motion"))motion.enabled=1;\n        else if (!strcmp(a,"--compact-motion"))')
    return one(s,'[--hdr-dir PRIVATE]','[--hdr-dir PRIVATE] [--hdr-motion]')

def stage():
    info=stage_pixels()
    p=STAGE/'prr_play.c'
    p.write_text(player(p.read_text()))
    return info

def build():
    os.environ.update(TMPDIR=str(OUT),ZIG_LOCAL_CACHE_DIR=str(OUT/'zig-local'),
                      ZIG_GLOBAL_CACHE_DIR=str(OUT/'zig-global'))
    info=stage()
    spec=importlib.util.spec_from_file_location('_motion_build',HERE.parents[3]/'prores-raw-encoder/build.py')
    app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
    app.P=STAGE;app.B=OUT
    inputs=[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c','hdr_frame.c','publish.c']
    report=app.build('x2v_prr_play',inputs,[],['-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA'])
    assert report['needed']==info['needed'] and report['exports']==info['exports']
    report.update(base=info['base'],parent=info['sha256'],gate=info['gate'],motion=True,
        static_pairs=1,reserve_bytes=8<<20,motion_pairs=3,installed=False,sdr_copy=False,
        imports_added=sorted(set(report['imports'])-set(info['imports'])),
        transforms={f.name:sha(f) for f in (HERE/'motion.py',HERE/'MotionSignal.inc',
            HERE/'motion_transport.inc',HERE/'motion_pixels.inc')})
    (OUT/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report['sha256'],report['imports_added'],flush=True)
if __name__=='__main__':build()
