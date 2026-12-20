"""Mock hardware boundaries only. Run the packaged six-photo transaction under mksh."""
import json,sys,hashlib,tarfile,os,subprocess,tempfile
from pathlib import Path
from drive_six import HERE,one
R=HERE.parents[2]
W=R/'local-verification/drive-hdr-20261217'
F=HERE.parent/'field-20261215'
sys.path.insert(0,str(F))
import test_six_job as job

def get(rel):
    m=json.loads((rel/'manifest.json').read_text())
    path=rel/m['package']
    assert hashlib.sha256(path.read_bytes()).hexdigest()==m['sha256']
    with tarfile.open(path) as f:
        p={Path(z.name).name:f.extractfile(z).read().decode() for z in f if z.name.endswith('.sh')}
    return [p[k]for k in ('six-job.sh','six-session.sh','supervisor.sh')]

def cases(rel):
    modes=get(rel)
    cases={'ok':0,'lost':33,'motion':31,'short':26,'unrelated':28,'exists':32,'full':32,'timeout':26,
           'video':10,'host':10,'storage':10,'stale':30}
    for label,expected in cases.items():job.scenario(*modes,label,expected)
    # Reuse the data generator, but send a physical-mode ticket instead of the menu capture.
    import inspect
    src=inspect.getsource(job.scenario)
    src=one(src,"'drive_mode':'E_DriveModes_Single(0)'","""'drive_mode':'E_DriveModes_SelfTimer(2)',
             'forward_input_events':'E_CameraKeyOption_Override(3)'""")
    src=one(src,"if name=='lost' else 'capture'","if name=='lost' else 'drive'")
    src=one(src,"'storage','stale']","'storage','stale','route','fast','wrong','mask','leave','blocked','disconnect','change','slow','depth']")
    env=vars(job).copy()
    exec(compile(src,'mock-drive-transaction','exec'),env)
    job.wrapper=job.wrapper.replace('E_DriveModes_Single(0)','E_DriveModes_SelfTimer(2)')
    job.model=one(job.model,'    echo 1 >>"$dev/clicks"',r'''
    case "$*" in
        *"-p debug_options")
          [ "$tag" != fast ] || { echo "debug_options = 2097152"; return; }
          [ "$tag" != blocked ] || { echo "debug_options = ???"; return; }
          [ "$tag" != disconnect ] || return 1
          echo 'debug_options = E_DebugOption_None(0)';return;;
        *"-p enabled_drive_modes")
          [ "$tag" != mask ] || { echo 'enabled_drive_modes = 251'; return; }
          echo 'enabled_drive_modes = 255';return;;
        *"do_exposure_extended2 true E_SessionOptions_SimpleDriveMode|E_SessionOptions_SkipAutoFocus|E_SessionOptions_MultiShotExposure 30000")
          echo 1 >>"$dev/clicks";;
        *) echo "unhandled: $*" >&2;exit 77;;
    esac''')
    job.model+=r'''
read1(){
    case "$tag:$1" in
      route:forward_input_events) echo 'E_CameraKeyOption_None(0)';return;;
      wrong:drive_mode) echo 'E_DriveModes_Single(0)';return;;
      slow:drive_mode) echo 'E_DriveModes_SlowBurst(6)';return;;
      depth:stream_group)
        if [ -f stage ] && [ "$(cat stage)" = requested ];then echo 'E_StreamGroup_Still14bitHs(18)';return;fi;;
      leave:forward_input_events|change:drive_mode)
        if [ -f stage ] && [ "$(cat stage)" = requested ];then echo 'lost';return;fi;;
    esac
    cat "$dev/$1";
}
'''
    extra={'fast':11,'route':11,'mask':11,'wrong':11,'blocked':11,'disconnect':11,'change':22,'leave':22,
           'slow':11,'depth':22}
    for label,expected in {**cases,**extra}.items():env['scenario'](*modes,label,expected)
    mods=json.loads((rel/'manifest.json').read_text())
    report={'archive':mods['sha256'],'host_only':True,'legacy':cases,'drive':{**cases,**extra}}
    (rel.parent/'job-tests.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS',2*len(cases)+len(extra))
if __name__=='__main__':cases(Path(sys.argv[1]))
