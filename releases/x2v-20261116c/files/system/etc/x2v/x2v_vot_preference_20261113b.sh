#!/system/bin/sh
# Scoped recovery for the one native preference temporarily owned by VOT.
# Caller supplies PREF_LEDGER and pref_log(). No policy change when no ledger.
pref_read_native() {
    timeout 3 odindb-send -s camera -p arbitrary_tracking 2>/dev/null |
        sed -n 's/^arbitrary_tracking = //p'
}
pref_valid_bool() { case "$1" in true|false) return 0;; *) return 1;; esac; }
pref_load() {
    P_ORIG= P_EXPECT= P_OWNED=
    [ -f "$PREF_LEDGER" ] || return 1
    read P_ORIG P_EXPECT P_OWNED < "$PREF_LEDGER" || return 1
    pref_valid_bool "$P_ORIG" && pref_valid_bool "$P_EXPECT" || return 1
    case "$P_OWNED" in 0|1) return 0;; *) return 1;; esac
}
pref_store() {
    pref_valid_bool "$1" && pref_valid_bool "$2" || return 1
    case "$3" in 0|1) ;; *) return 1;; esac
    action=store
    [ "${X2V_PREF_DAEMON:-0}" != 1 ] || action=store_guarded
    "${X2V_PREF_ATOMIC:-/system/bin/x2v_prefsync_20261113b}" "$action" "$1" "$2" "$3"
}
pref_capture() {
    [ ! -e "$PREF_LEDGER" ] || { pref_log pending_recovery; return 1; }
    value=$(pref_read_native);pref_valid_bool "$value" || { pref_log read_failed; return 1; }
    pref_store "$value" "$value" 0
}
pref_restore() {
    [ -e "$PREF_LEDGER" ] || return 0
    pref_load || { pref_log invalid_ledger; return 1; }
    current=$(pref_read_native);pref_valid_bool "$current" || { pref_log read_failed; return 1; }
    if [ "$P_OWNED" = 1 ] && [ "$current" = "$P_EXPECT" ] && [ "$current" != "$P_ORIG" ]; then
        timeout 3 odindb-send -s camera -p arbitrary_tracking -- "$P_ORIG" >/dev/null 2>&1 || return 1
        current=$(pref_read_native)
        [ "$current" = "$P_ORIG" ] || { pref_log restore_unconfirmed; return 1; }
    fi
    # A different native current value wins over an older temporary override.
    "${X2V_PREF_ATOMIC:-/system/bin/x2v_prefsync_20261113b}" clear || return 1
    pref_log recovered
}
pref_commit_request() {
    pref_load || { pref_log invalid_ledger; return 1; }
    case "$1" in
      arm)
        pref_valid_bool "$2" || return 1
        # Returning to the original value must retain any old override until
        # native readback confirms it; a crash before the write remains safe.
        [ "$2" = "$P_ORIG" ] && return 0
        pref_store "$P_ORIG" "$2" 1;;
      intent|invalidate) pref_valid_bool "$2" || return 1;pref_store "$2" "$2" 0;;
      *) return 1;;
    esac
}
if [ "${1:-}" = recover ]; then
    PREF_LEDGER=/blackbox/x2v-native-20261011/video/vot-arbitrary-preference
    pref_log() { echo "PREF_RECOVERY $*"; }
    pref_restore
    exit $?
fi
