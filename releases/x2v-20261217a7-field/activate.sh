#!/system/bin/sh
# Requires 20261216d2; publish selector LAST. No stock or previous release files changed.
set -eu
D=/blackbox/x2v-shutter-20261217a7
STATE=/tmp/x2v-product/state.json
SP=/system/etc/x2v/x2v_product_boot_20261216d2.sh
BOOT=/system/etc/x2v/x2v_product_boot_20261217a7.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261217a7.sh
fail() { echo "FAIL $*" >&2; exit 1; }
current_photo() {
    v=$(cat "$STATE")
    echo "$v" | grep -Fq '"usb_hold":false' || fail storage_busy
    for key in '"mode":"photo"' '"session":"down"' '"source_pid":0,' '"job_kind":""' '"fresh":true' '"photo_ready":true';do echo "$v"|grep -Fq "$key"||fail not_safe_photo;done
    p=$(printf "%s\n" "$v"|sed -n 's/.*"supervisor_pid":\([0-9]*\).*/\1/p')
    case "$p" in ""|*[!0-9]*|0|1) fail owner;; esac
    runtime=$(tr "\000" " " </proc/"$p"/cmdline); [ -n "$runtime" ] || fail owner
}
newest() { ls -1 /system/etc/x2v/x2v_product_boot_*.sh | LC_ALL=C sort | tail -1; }
health() {
    timeout 4 odindb-send -s error -p active_error|grep -qx "active_error = false" || fail native_error
    timeout 4 odindb-send -s camera -p stream_group | grep -q E_StreamGroup_Still16bit || fail not_stock_graph
    grep -q " /system .* ro," /proc/mounts || fail system_not_readonly
    timeout 3 odindb-send -s system -p system_state | grep -qx 'system_state = E_SystemState_Active(1)' || fail inactive
    timeout 3 odindb-send -s system -p battery_status | grep -qx 'battery_status = E_BatteryStatus_Normal(0)' || fail battery
    timeout 3 odindb-send -s system -p temperature_status | grep -Eq 'E_TemperatureStatus_(Low|Moderate)' || fail thermal
    store=$(timeout 4 odindb-send -s storage -p export_storage_to_pc,ptp_mode_enabled,storage_processing_counter,format_active,remove_active)
    for k in 'export_storage_to_pc = false' 'ptp_mode_enabled = false' 'storage_processing_counter = 0' 'format_active = false' 'remove_active = false'; do
        printf '%s\n' "$store" | grep -qx "$k" || fail storage_busy
    done
    [ "$(newest)" = "$SP" ] || fail unexpected_selected_boot
}

G=/blackbox/x2v-native-20261011/gui-startup-20261217a7
LOADER=/system/lib64/libx2v_gui_motion_20261217a7.so
cd "$D"
current_photo
health
sha256sum -c tools.sha >/dev/null || fail tools
sha256sum -c /blackbox/x2v-shutter-20261216d2/runtime.sha >/dev/null || fail fallback
[ ! -f /blackbox/x2v-native-20261011/video/drive-before-video ] || fail restore_pending
files=
reserve() {
    unit=$(stat -f -c %S /system)
    avail=$(stat -f -c %a /system)
    n=0
    for dst in "$@";do
        [ ! -e "$dst" ] && [ ! -e "$dst.pending" ] || fail unexpected_file
        n=$((n + $(stat -c %s "payload$dst") + unit))
    done
    [ "$unit" -gt 0 ] && [ "$((avail * unit))" -gt "$((n + 1048576))" ] || fail system_space
}
case "$1" in
stage)
    case "$runtime" in *"/blackbox/x2v-shutter-20261216d2/supervisor.sh"*) ;; *) fail owner;; esac
    [ ! -e "$G" ] && [ ! -e "$D/supervisor.sh" ] || fail stage_exists
    sha256sum -c payload.sha >/dev/null || fail payload
    for dst in /system/bin/x2v_prr_play_20261217a7 /system/lib64/libx2v_quality50_20261217a7.so /system/bin/x2v_auto6_20261215020c9776 /system/bin/x2v_pref_wait_20261215y /system/lib64/libx2v_gui_motion_20261217a7.so /system/lib64/libx2v_quality24_20261217a7.so /system/lib64/libx2v_quality25_20261217a7.so /system/lib64/libx2v_quality30_20261217a7.so;do
        if [ -e "$dst" ]; then cmp "payload$dst" "$dst" || fail dependency;else files="$files $dst";fi
    done
    reserve $files "$STUB" "$BOOT"
    awk '$2=="/blackbox" && $4 !~ /(^|,)noexec(,|$)/ {ok=1} END{exit !ok}' /proc/mounts || fail storage
    for dst in "$D/x2v_vot_preference_daemon_20261113f_z.sh" "$D/af-watch.sh" "$D/six-session.sh" "$D/six-job.sh" "$D/session.sh"; do [ ! -e "$dst" ] || fail stage_exists;done
    [ ! -e "$D/flat.awk" ] || fail stage_exists
    mv "payload$D/flat.awk" "$D/flat.awk"
    for extra in g50.conf allow-auto6;do
        [ ! -e "$D/$extra" ] || fail stage_exists
        mv "payload$D/$extra" "$D/$extra"
    done
    mv "payload$G" "$G"
    for dst in "$D/x2v_vot_preference_daemon_20261113f_z.sh" "$D/af-watch.sh" "$D/six-session.sh" "$D/six-job.sh" "$D/session.sh" "$D/supervisor.sh"; do mv "payload$dst" "$dst";done;;
publish)
    case "$runtime" in *"$D/supervisor.sh"*) ;; *) fail owner;; esac
    [ "$(cat runtime-test)" = READY ] || fail no_trial
    grep -Fq "$LOADER" /proc/$(pidof camera-gui)/maps || fail gui_not_loaded
    sha256sum -c runtime.sha >/dev/null || fail runtime
    sed -n '\|  payload/system/etc/x2v/|p' payload.sha | sha256sum -c - >/dev/null || fail payload
    for rate in 24 25 30;do
        [ "$(cat "pass-$rate")" = "PASS-$rate" ] || fail "no_pass_$rate"
    done
    [ "$(cat qa-done)" = PASS ] || fail no_qa
    [ "$(cat accepted-drive)" = PASS ] || fail no_drive
    [ "$(cat accepted-six-drive)" = PASS ] || fail no_six_drive
    [ "$(cat accepted-30-burst)" = PASS ] || fail no_30_burst
    [ "$(cat pass-50)" = PASS-50 ] || fail no_pass_50
    sh ./preflight.sh stock >/dev/null || fail not_photo
    [ "$(readlink /proc/$(pidof x2v_prr_play_20261217a7)/exe)" = "/system/bin/x2v_prr_play_20261217a7" ] || fail player
    [ ! -e "$D/boot-used" ] && [ ! -e "$D/boot-approved" ] || fail previous_trial
    echo "$D" > "$D/boot-once" || fail arm_trial
    files="$STUB $BOOT"
    reserve $files;;
*) fail action;;
esac
for dest in $files; do
    [ ! -e "$dest" ] && [ ! -e "$dest.pending" ] || fail unexpected_file
done
if [ -z "$files" ];then
    sha256sum -c runtime.sha >/dev/null || fail runtime
    echo "OK 20261217a7 $1";exit 0
fi
rw=0
cleanup() {
    rc=$?
    trap - EXIT HUP INT TERM
    if [ "$rw" = 1 ]; then
        for dest in $files;do rm -f "$dest.pending";done
        mount -o remount,ro /system || exit 10
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 128' INT TERM HUP
mount -o remount,rw /system
rw=1
for dest in $files; do
    cp "payload$dest" "$dest.pending"
    chmod 755 "$dest.pending"
    restorecon "$dest.pending"
    cmp "payload$dest" "$dest.pending"
    mv "$dest.pending" "$dest"
    restorecon "$dest"
    cmp "payload$dest" "$dest"
done
if [ "$1" = publish ];then [ "$(newest)" = "$BOOT" ] || fail selector;fi
sync
echo "OK 20261217a7 $1"
