"""Build the temporary fast transition from pinned 14j session code."""
from pathlib import Path
import hashlib
HERE=Path(__file__).resolve().parent

def one(s,a,b):
    if s.count(a)!=1:raise ValueError(a)
    return s.replace(a,b)

def patch(s):
    inc=(HERE/'entry.inc').read_text()
    a=s.index('    verify "$SP"')
    b=s.index('    [ "$(getprop init.svc.camera-service)"',a)
    old=s[a:b]
    for v in ('SP','CONF','LIB','OBSERVER','GUARD','PREF_HELPER','PREF_DAEMON','PREF_ATOMIC','ENTRY','AF_INTENT_HELPER'):
        assert f'verify "$'+'%s"'%v in old and '  $'+v+'\n' in inc
    s=s[:a]+'''    log s9_preflight
    [ "$TRIAL_VOT" = 1 ] && [ -n "$LIB_SHA" ] && entry_verify || { log s9_manifest_rejected; return 4; }
    log s9_verified
'''+s[b:]
    s=one(s,'enter() {\n    ENTERING=1',inc+'\nenter() {\n    ENTERING=1')
    a=s.index('    critical && { log "enter_refused')
    b=s.index('    cancel_enter &&',a)
    s=s[:a]+'''    ep_error=$(err)
    case "$ep_error" in
        ''|*/0) log "enter_refused error=$ep_error"; echo down > "$LIVE/session"; return 8;;
        40/*) log usb_prompt_pending; echo down > "$LIVE/session"; return 11;;
    esac
'''+s[b:]
    a=s.index('    wait_idle\n    if [ "$(field live_view_state)"',s.index('enter() {\n    ENTERING=1'))
    b=s.index('    setprop ctl.stop camera-service',a)
    s=s[:a]+'''    log s9_pref_safe
    entry_stop_stock || {
        log s9_stock_refused
        echo down > "$LIVE/session"
        pref_restore || log preference_recovery_failed
        return 4
    }
    log s9_stock_quiet
'''+s[b:]
    s=one(s,'    wait_normal 40 && wait_idle || ok=0',
          '    ep_service=$p; entry_idle normal 40 || ok=0')
    s=one(s,'if . "$AF_INTENT_HELPER" && af_intent_clear_at_entry "$p";',
          'if . "$AF_INTENT_HELPER" && entry_clear_intent "$p";')
    s=one(s,r'''    live_view true && wait_idle && wait_field stream_group 'E_StreamGroup_Still16bit\(0\)' 8 && return 0''',
          r'''    if [ "${S9_ENTRY_LIVE:-0}" = 1 ]; then
        live_view true && entry_idle still 8 && return 0
    else
        live_view true && wait_idle && wait_field stream_group 'E_StreamGroup_Still16bit\(0\)' 8 && return 0
    fi''')
    a=s.index('    [ "$ok" = 1 ] && live_on || ok=0',s.index('enter() {\n    ENTERING=1'))
    b=s.index('    [ "$ok" = 1 ] && drive_prepare',a)
    s=s[:a]+'''    S9_ENTRY_LIVE=1
    [ "$ok" = 1 ] && live_on || ok=0
    S9_ENTRY_LIVE=0
    [ "$ok" = 1 ] && live_view false && entry_idle any || ok=0
    if [ "$ok" = 1 ] && [ "$ep_group" = 'E_StreamGroup_Still16bit(0)' ]; then
        op teardown_current_dcam_stream_group && entry_idle off 8 || ok=0
    fi
    if [ "$ok" = 1 ] && [ "$ep_group" != 'E_StreamGroup_Max(255)' ];then
        entry_idle off 8 || ok=0
    fi
    log "s9_still_finished ok=$ok"
'''+s[b:]
    s=one(s,r'''    [ "$ok" = 1 ] && op setup_dcam_stream_group 13 && wait_idle &&
        wait_field stream_group 'E_StreamGroup_LiveviewRawCalib\(13\)' 8 || ok=0''',
          '''    [ "$ok" = 1 ] && op setup_dcam_stream_group 13 && entry_idle video || ok=0
    log "s9_graph_ready ok=$ok"''')
    s=one(s,'    echo "$FPS" > "$LIVE/fps"', '    log s9_inputs_live\n    echo "$FPS" > "$LIVE/fps"')
    return s
