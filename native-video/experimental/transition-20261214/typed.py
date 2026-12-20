from patch import HERE,one
import roundc
from roundc import supervisor
READER='/system/bin/x2v_s9state_f09b20cb'
SHA='f09b20cb261b3fbd09bd059c2605a18143a06d57bb7eef638590bf29d3fd4ec4'
def session(base):
    s=roundc.session(base)
    s=one(s,'$SP_SHA  $SP\n',SHA+'  $S9_READ\n$SP_SHA  $SP\n')
    s=one(s,'entry_owner() {','S9_READ='+READER+'\n'+(HERE/'typed.inc').read_text()+'\nentry_owner() {')
    a=s.index('    if [ -e "$GUARD_ORIG" ] || ! drive_preflight;')
    b=s.index('    cancel_enter &&',a)
    s=s[:a]+'''    s9_start_prefs || {
        log s9_preferences_failed
        pref_restore || log preference_recovery_failed
        echo down > "$LIVE/session"
        return 4
    }
'''+s[b:]
    s=one(s,'&& drive_prepare || ok=0','&& s9_prepare_drive || ok=0')
    s=one(s,'if s9_arm initial;','if s9_checked_arm initial;')
    s=one(s,'if ! s9_arm final;','if ! s9_checked_arm final;')
    s=one(s,'if entry_intent_read final &&','if s9_check_intent &&')
    for name in ['touch_tracking','focus_point','arbitrary_tracking']:
        s=one(s,'|| af_intent_set '+name,'|| s9_put_intent '+name)
    return s
