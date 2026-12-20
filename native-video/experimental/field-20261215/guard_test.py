"""Run the real transaction control flow under mksh with file-backed fake settings."""
import tempfile,subprocess,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
mk=HERE.parents[1]/'outputs/runtime/mksh-r56-host/mksh'
def run():
    content=(HERE/'six-session.sh').read_text()
    subprocess.run([mk,'-n'],input=content,text=True,check=True)
    script=content[content.index('journal(){'):]
    script=script.replace(' && sync\n',' && :\n')
    idx=script.index('timeout 45 odindb-send')
    script=script[:idx]+'''mock_expose\n'''+script[script.index('ack=$?',idx):]
    seed='''
set -u
action=$1
log(){ echo "$*" >>events; }
healthy(){ [ "$fault" != heat ]; }
photo(){ [ "$fault" != video ]; }
store_ready(){ [ "$fault" != usb ]; }
idle(){ return 0; }
drain(){ idle; }
get(){ echo 'unchanged parameters'; }
read1(){ cat "$1"; }
same(){ [ "$(read1 "$1")" = "$2" ]; }
put(){
    printf '%s\n' "$3" >"$1"
    if [ "$fault" = "$1" ] && [ ! -e once ]; then touch once; return 1;fi
    return 0
}
listing(){ : >"$1";if [ "$1" = after ];then printf 'a\nb\nc\nd\ne\nf\n' >after;fi; }
mock_expose(){ echo request >>calls;[ "$fault" != lost ]; }
'''
    seed=seed.replace('cat "$1";','cat "mock/$1";').replace('>"$1"\n    if','>"mock/$1"\n    if')
    script=script[:script.index("listing(){")]+script[script.index('log begin'):]
    for fault in ('ok','usb','heat','video','ael_user','image_format','multishot_control_mode','lost','five'):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)
            old=dict(image_format='E_ImageFormat_RawHeif(3)',drive_mode='E_DriveModes_Single(0)',ael_user='false',
                ael_reset_after_exposure='true',ae_lock_enabled='true',multishot_control_mode='E_MultiShotMode_SingleShot(0)',
                live_view_state='E_LiveViewState_Active(1)',stream_group='E_StreamGroup_Still16bit(0)',
                exposures_in_multishot_session='5' if fault=='five' else '6')
            dev=d/'mock';dev.mkdir()
            for k,v in old.items():(dev/k).write_text(v)
            def go(action):
                return subprocess.run([mk,'-s',action],text=True,input=seed+script,env={**os.environ,'fault':fault},
                    cwd=d,capture_output=True,timeout=5)
            p=go('capture')
            assert (p.returncode==0)==(fault=='ok'),(fault,p.returncode,p.stderr,(d/'events').read_text())
            assert go('recover').returncode==0
            assert all((dev/k).read_text().strip()==v for k,v in old.items()),fault
            requests=(d/'calls').read_text().splitlines() if (d/'calls').exists()else []
            assert len(requests)==int(fault in ['ok','lost','five']),fault
    print('mksh: 9 cases, no capture retry, original format and exposure settings restored')
if __name__=='__main__':run()
