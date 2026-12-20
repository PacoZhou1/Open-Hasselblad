"""Exercise entry on host with missing, busy and changing ownership reports."""
from pathlib import Path
import subprocess, tempfile
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]/'local-verification/remaining-20261214'

def test():
    fields='setup_dcam_stream_group_active start_dcam_stream_active stop_dcam_stream_active teardown_current_dcam_stream_group_active set_live_view_active do_exposure_active do_exposure_extended_active do_exposure_extended2_active find_focus_active zoom_active'.split()
    case={k:'false' for k in fields}
    case.update(exposures_processing_counter='0',stream_group='E_StreamGroup_Still16bit(0)',live_view_state='E_LiveViewState_Active(1)',liveview_transport_mode_current='E_LiveviewTransportMode_None(0)',crop_mode_current='E_CropMode_None(0)')
    af=dict(touch_tracking='false',arbitrary_tracking='true',focus_point='327685000',af_status='E_AutoFocusStatus_Idle(1)',find_focus_active='false',find_focus_extended_active='false',start_session_active='false',stop_session_active='false')
    entry=(HERE/'entry.inc').read_text().replace('/proc/$ep_pid','proc/$ep_pid').replace('/proc/$ep_service','proc/$ep_service')
    orig=(BASE/'transition/intent.sh').read_text()
    assert 'af_intent_clear_at_entry' in orig
    dec=orig[orig.index('af_intent_decimal()'):orig.index('af_intent_set()')]
    harness=r'''
set -u
BUSY=x IDLE=x STATE=x LIVE=. SERVICE=$PWD/service ep_service=124 PRELOAD=trial
cancel_enter(){ [ -f cancel ]; }
log(){ echo "$*" >> trace; }
timeout(){
    case "$6" in
        x,*) cat capture;;
        *af_status*) cat af;;
        *) cat final;;
    esac
}
af_intent_set(){ echo "set $1 $2" >> trace; }
af_intent_clear_at_entry(){ echo slow >> trace;return 11; }
pref_commit_request(){ echo ledger >> trace;[ ! -f changed ] || echo 703 >service.pid; }
sleep(){ :; }
'''
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        def write(name,s):(d/name).write_text(s)
        def data(opts):return ''.join(k+' = '+v+'\n' for k,v in opts.items())
        (d/'proc/124').mkdir(parents=True)
        write('service','');(d/'proc/124/exe').symlink_to(d/'service')
        write('service.pid','124\n')
        write('proc/124/environ','QT=1\0LD_PRELOAD=trial\0')
        write('job',harness+dec+entry+'\n"$@"\n')
        def run(*argv,ok=False):
            write('trace','')
            r=subprocess.run(['bash','job']+list(argv),cwd=d,text=True,stderr=subprocess.PIPE)
            assert not r.stderr and (r.returncode==0)==ok,(argv,r.returncode,r.stderr)
            return (d/'trace').read_text()
        write('capture',data(case));run('entry_read',ok=True)
        for k in fields:
            write('capture',data({**case,k:'true'}));run('entry_read')
        for k in case:
            write('capture',data({a:b for a,b in case.items() if a!=k}));run('entry_read')
        write('capture',data(case)+'find_focus_active = false\n');run('entry_read')
        write('capture',data(dict(case,exposures_processing_counter='1')));run('entry_read')
        expected=dict(touch_tracking='false',arbitrary_tracking='false',focus_point='327685000')
        write('final',data(expected));write('af',data(af))
        clear=lambda **kw:run('entry_clear_intent','124',**kw)
        assert 'ledger\nset arbitrary_tracking false\n' in clear(ok=True)
        for k in ['find_focus_active','find_focus_extended_active','start_session_active','stop_session_active']:
            write('af',data({**af,k:'true'}));assert 'slow' in clear()
        write('af',data(dict(af,focus_point='not-a-number')));assert 'slow' in clear()
        write('af',data(dict(af,touch_tracking='true',focus_point=str(327685000+(1<<30)))))
        assert 'set focus_point 327685000' in clear(ok=True)
        write('final',data(dict(expected,focus_point='0')));assert 'unconfirmed' in clear()
        write('changed','')
        assert 'set ' not in clear()
        write('service.pid','124\n');write('cancel','')
        assert 'set ' not in clear()
        print('PASS complete snapshot, busy/missing/duplicate, AF ownership changes, idle cleanup, point preservation, fallback and cancellation')
if __name__=='__main__':test()
