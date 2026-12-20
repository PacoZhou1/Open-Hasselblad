"""Optional post-C8 native-only transform. No camera or device actions."""
import hashlib,importlib.util,json,os,shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCAL=HERE.parents[6]/'local-verification'
BASE=LOCAL/'recovery-20261216/audit-play/hdr-output/motion-hdr'
OUT=BASE/'reclaim'
STAGE=OUT/'src'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()

def transform(s):
    pre='    int surface=next_surface(p);'
    assert s.count(pre)==1
    return s.replace(pre,'''    /* C8 froze the decision at the previous publish. A viewer may
     * have released the oldest pair during this frame's native decode.
     * Only collect after the previous writer has completed; never wait
     * for a file, an acknowledgment or a writer that is still writing. */
    if(motion.active && scale==8 && atomic_load(&motion.backpressure) &&
       (!p->writing || atomic_load(&p->published)==p->generation)) {
        join_write(p);
        m_reap();
        atomic_store(&motion.backpressure,m_free_slot()<0 || !m_room(2));
    }
'''+pre)

def build():
    info=json.loads((BASE/'receipt.json').read_text())
    assert info['sha256']==sha(BASE/'x2v_prr_play')=='b1c996b37972d067305ca5d655d950aae86e0859be1d20cdb7b0e1f8cf08ba39'
    assert all(sha(BASE/'src'/k)==v for k,v in info['sources'].items())
    STAGE.mkdir(exist_ok=True,parents=True)
    for f in (BASE/'src').iterdir():
        if f.is_file():shutil.copyfile(f,STAGE/f.name)
    src=STAGE/'prr_play.c'
    src.write_text(transform(src.read_text()))
    os.environ.update(TMPDIR=str(OUT),ZIG_LOCAL_CACHE_DIR=str(OUT/'zig-local'),
                      ZIG_GLOBAL_CACHE_DIR=str(OUT/'zig-global'))
    spec=importlib.util.spec_from_file_location('_reclaim_build',HERE.parents[4]/'prores-raw-encoder/build.py')
    app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
    app.P=STAGE;app.B=OUT
    inputs=[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c','hdr_frame.c','publish.c']
    report=app.build('x2v_prr_play',inputs,[],['-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA'])
    assert all(report[k]==info[k]for k in ['needed','exports','imports'])
    report.update(base=info['base'],parent=info['sha256'],gate=info['gate'],motion=True,
        static_pairs=1,reserve_bytes=8<<20,motion_pairs=3,installed=False,sdr_copy=False,
        imports_added=[],transforms={'reclaim.py':sha(HERE/'reclaim.py')})
    (OUT/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report['sha256'],flush=True)

if __name__=='__main__':build()
