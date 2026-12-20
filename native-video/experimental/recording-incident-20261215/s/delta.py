"""Same guarded route and clock as R, plus the reviewed Q handoff and less control chatter."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import logic
sys.path.insert(0,str(HERE.parent.parent/'transition-20261214'))
import handoff
one=logic.one

def upgrade(s):
    s=handoff.patch(s)
    s=one(s,'    ep_error=\n    if s9_get entry;then', """    ep_error=
    ep_stock=$(pidof camera-service)
    if s9_get entry;then""")
    # Race with a just-published service. Retry the *read*, not an ambiguous write.
    s=one(s,'    ep_af=$(timeout 2 odindb-send -s camera -p "$ep_fields" 2>/dev/null) || return 1',
          '''    if ! ep_af=$(timeout 2 odindb-send -s camera -p "$ep_fields" 2>/dev/null);then
        entry_owner "$af_intent_pid" && ! cancel_enter || return 1
        log entry_focus_read_retry
        ep_af=$(timeout 2 odindb-send -s camera -p "$ep_fields" 2>/dev/null) || return 1
    fi''')
    s=one(s,'    ep_reply=$(timeout 2 "$S9_READ" "$1" 2>/dev/null) || return 1',
          '''    if ! ep_reply=$(timeout 2 "$S9_READ" "$1" 2>/dev/null);then
        ! cancel_enter || return 1
        case "$1" in
            entry) [ -n "$ep_stock" ] && [ "$(pidof camera-service)" = "$ep_stock" ] || return 1;;
            *) entry_owner "$ep_service" || return 1;;
        esac
        log "entry_read_retry type=$1"
        ep_reply=$(timeout 2 "$S9_READ" "$1" 2>/dev/null) || return 1
    fi''')
    # Do not re-start native camera while our instance still has the service.
    s=one(s,'    if [ "${1:-}" = usb ] && [ -n "$p" ] && [ -d "/proc/$p" ]; then\n        log usb_source_exit_unconfirmed',
          '''    if [ -n "$p" ] && [ -d "/proc/$p" ]; then
        log source_exit_unconfirmed''')
    return s

def system(s):
    a=s.index('    if [ "$JOB_KIND" = enter ];then',s.index('watch_system() {'))
    b=s.index('    SYS_JOB="$BG_PID $BG_PS"',a)
    assert s[a:b].count('system_state,debug_options')==2
    return s[:a]+(HERE/'sample.inc').read_text()+s[b:]

def parts():
    out=logic.parts()
    out['supervisor.sh']=system(out['supervisor.sh'])
    k,=[v for v in logic.source()[1] if v.endswith('/session.sh')]
    out['session.sh']=upgrade(logic.source()[1][k].decode())
    return out
