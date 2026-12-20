#!/system/bin/sh
# Requires 20261219a1; publish selector LAST. No stock or previous release files changed.
set -eu
D=/blackbox/x2v-shutter-20261220a2
STATE=/tmp/x2v-product/state.json
SP=/system/etc/x2v/x2v_product_boot_20261219a1.sh
BOOT=/system/etc/x2v/x2v_product_boot_20261220a2.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261220a2.sh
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

G=/blackbox/x2v-native-20261011/gui-startup-20261220a2
LIB=/system/lib64/libx2v_gui_motion_20261220a2.so
A=/blackbox/x2v-shutter-20261219a1
cd "$D"
current_photo
health
case "$runtime" in *"$A/supervisor.sh"*) ;; *) fail owner;; esac
[ "$(cat "$A/boot-approved")" = "$A" ] || fail parent
sha256sum -c "$A/runtime.sha" >/dev/null || fail fallback
sha256sum -c payload.sha >/dev/null || fail transfer
test ! -e "$G" && test ! -e "$D/supervisor.sh" || fail exists
test ! -e /blackbox/x2v-native-20261011/video/drive-before-video || fail capture
need=1048576
for f in "$LIB" "$STUB" "$BOOT";do
    [ ! -e "$f" ] && [ ! -e "$f.pending" ] || fail exists
    need=$((need+8192+$(stat -c %s "payload$f")))
done
[ "$(( $(stat -f -c %a /system) * $(stat -f -c %S /system) ))" -gt "$need" ] || fail space
mv "payload$G" "$G"
mv "payload$D/supervisor.sh" "$D/supervisor.sh"
echo "$D" >boot-once
trap 'mount -o remount,ro /system || exit 88' EXIT
trap 'exit 9' INT TERM HUP
mount -o remount,rw /system
for f in "$LIB" "$STUB" "$BOOT";do
    cp "payload$f" "$f.pending"
    chmod 755 "$f.pending"
    restorecon "$f.pending"
    cmp "payload$f" "$f.pending"
    if [ "$f" = "$BOOT" ]; then
        sha256sum -c runtime.sha >/dev/null || fail runtime
        current_photo
    fi
    mv "$f.pending" "$f"
    restorecon "$f"
    cmp "payload$f" "$f"
done
sync
[ "$(newest)" = "$BOOT" ] || fail not_selected
echo OK

