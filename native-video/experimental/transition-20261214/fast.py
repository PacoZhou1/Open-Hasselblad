"""Limit the handoff to one native warm-up and leave the cold recovery intact."""
from patch import HERE,one
import typed
from typed import READER,SHA

def session(base):
    s=typed.session(base)
    a=s.index('s9_progress() {')
    b=s.index('s9_preview() {',a)
    s=s[:a]+(HERE/'fast_clock.inc').read_text()+'\n'+s[b:]
    s=one(s,'    s9_status && [ "$ep_pv" = 0 ] && [ "$TRIAL_VOT" = 1 ] &&',
          '''    s9_status && [ "$ep_pv" = 0 ] && [ "$ep_raw" -ge $((ep_from+6)) ] &&
        [ "$TRIAL_VOT" = 1 ] &&''')
    s=one(s,'    log owned_ready','    log "owned_ready live=$ep_live group=$ep_group"')
    s=one(s,'    [ "$ok" = 1 ] && live_on || ok=0','''    if [ "$ok" = 1 ];then
        if [ "$ep_group" = 'E_StreamGroup_Still16bit(0)' ] &&
           [ "$ep_live" = 'E_LiveViewState_Active(1)' ] && entry_owner "$ep_service" &&
           entry_read && [ "$ep_group" = 'E_StreamGroup_Still16bit(0)' ] &&
           [ "$ep_live" = 'E_LiveViewState_Active(1)' ] &&
           [ "$ep_transport:$ep_crop" = 'E_LiveviewTransportMode_None(0):E_CropMode_None(0)' ]; then
            log s9_already_warm
        else live_on || ok=0;fi
    fi''')
    s=one(s,'    p=$(owned_pid);[ -n "$p" ] || return 1',
       '    if [ "$ENTERING" = 1 ];then p=$ep_service;entry_owner "$p" || return 1;else p=$(owned_pid);[ -n "$p" ] || return 1;fi')
    s=one(s,'    p=$(owned_pid)\n    [ -n "$p" ] || return 1\n    toybox nohup sh',
       '''    if [ "$ENTERING" = 1 ];then p=$ep_service;entry_owner "$p" || return 1
    else p=$(owned_pid); [ -n "$p" ] || return 1;fi
    toybox nohup sh''')
    # The renderer is never allowed to publish before the last input check.
    s=one(s,'    ep_error=$(err)\n    case "$ep_error" in',
          '''    ep_error=
    if s9_get entry;then
        case "$ep_reply" in '0 '*) ep_error=none;; esac
    fi
    [ -n "$ep_error" ] || ep_error=$(err)
    case "$ep_error" in''')
    s=one(s,'    log "enter gui_mode=$GUI_MODE view=$VIEW cgroup=$(grep cpuacct /proc/$$/cgroup | cut -d: -f3)"',
          '    log "enter gui_mode=$GUI_MODE view=$VIEW"')
    return s

def supervisor(base):
    s=typed.supervisor(base)
    s=one(s,'    if [ "$JOB_KIND" = rec ]; then\n        # Avoid a three-process pipeline',
        '    if [ "$JOB_KIND" = rec ] || [ "$JOB_KIND" = enter ]; then\n        # Avoid a three-process pipeline')
    return s
