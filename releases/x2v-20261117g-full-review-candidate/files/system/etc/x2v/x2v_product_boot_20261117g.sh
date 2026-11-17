#!/system/bin/sh
# Recover borrowed tracking preference before the extension takes over the GUI.
# Failure leaves the original camera service/GUI alone; no relaunch loop.
PATH=${X2V_PREF_BOOT_PATH:-/sbin:/system/sbin:/system/bin:/system/xbin}
export PATH
# Weston starts the hook with FIFO priority; match the existing G supervisor.
chrt -o -p $$ 0 >/dev/null 2>&1 || true
set -u
X2V_PREF_HELPER=${1:-/system/etc/x2v/x2v_vot_preference_20261113b.sh}
X2V_PREF_NEXT=${2:-/system/etc/x2v/x2v_video_supervisor_20261117g.sh}
X2V_PREF_LOG=${3:-/blackbox/x2v-native-20261011/video/preference-boot.log}
x2v_pref_log() { echo "$(date +%s) $*" >> "$X2V_PREF_LOG"; }
x2v_pref_uptime() {
    read x2v_pref_up x2v_pref_unused < /proc/uptime || return 1
    echo "${x2v_pref_up%%.*}"
}
x2v_pref_blackbox_mounted() {
    # Device mount verified: /dev/block/by-name/blackbox -> /blackbox (ext4).
    while read x2v_pref_device x2v_pref_mount x2v_pref_options; do
        [ "$x2v_pref_mount" != /blackbox ] || return 0
    done < /proc/mounts
    return 1
}
[ -f "$X2V_PREF_HELPER" ] && [ -f "$X2V_PREF_NEXT" ] || {
    x2v_pref_log recovery_script_missing
    exit 15
}
x2v_pref_start=$(x2v_pref_uptime) || exit 14
x2v_pref_deadline=$((x2v_pref_start + 60))
while :; do
    if x2v_pref_blackbox_mounted && [ "$(getprop init.svc.camera-service)" = running ] &&
       timeout 2 odindb-send -s system -p system_state 2>/dev/null | grep -q 'E_SystemState_Active(1)'; then
        break
    fi
    x2v_pref_now=$(x2v_pref_uptime) || exit 14
    [ "$x2v_pref_now" -lt "$x2v_pref_deadline" ] || {
        x2v_pref_log original_service_or_storage_not_ready
        exit 14
    }
    sleep .25
done
x2v_pref_log recovery_begin
timeout 15 sh "$X2V_PREF_HELPER" recover
x2v_pref_rc=$?
if [ "$x2v_pref_rc" -ne 0 ]; then
    x2v_pref_log "recovery_failed rc=$x2v_pref_rc"
    exit "$x2v_pref_rc"
fi
x2v_pref_log recovery_confirmed_start_extension
exec sh "$X2V_PREF_NEXT"
