#!/system/bin/sh
# Requires 12b; publish selector LAST. No stock or previous release files changed.
set -eu
D=/blackbox/x2v-shutter-20261213a
STATE=/tmp/x2v-product/state.json
SP=/system/etc/x2v/x2v_product_boot_20261212b.sh
BOOT=/system/etc/x2v/x2v_product_boot_20261213a.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261213a.sh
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

cd "$D"
current_photo
case "$runtime" in *"$D/supervisor.sh"*) ;; *) fail owner;; esac
health
grep -q ' pass 30 colour=' qa-events || fail no_complete_30
grep -q '"dropped":0,' rate30-video.json && grep -q '"lost":0,' rate30-video.json || fail clip
[ ! -f /blackbox/x2v-native-20261011/video/drive-before-video ] || fail restore_pending
timeout 3 odindb-send -s camera -p drive_mode | grep -Fq 'E_DriveModes_Single(0)' || fail wrong_drive
sha256sum -c payload.sha >/dev/null || fail payload
sed -n '3,/^X2V_FILES/{ /^X2V_FILES/!p; }' "${STUB##*/}" | sha256sum -c - >/dev/null || fail dependency
for dest in "$STUB" "$BOOT"; do
    [ ! -e "$dest" ] && [ ! -e "$dest.pending" ] || fail unexpected_file
done
[ "$(stat -f -c %a /system)" -gt 48 ] || fail system_space
rw=0
cleanup() {
    rc=$?
    trap - EXIT HUP INT TERM
    if [ "$rw" = 1 ]; then
        rm -f "$STUB.pending" "$BOOT.pending"
        mount -o remount,ro /system || exit 10
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 128' INT TERM HUP
mount -o remount,rw /system
rw=1
for dest in "$STUB" "$BOOT"; do
    cp "${dest##*/}" "$dest.pending"
    chmod 755 "$dest.pending"
    restorecon "$dest.pending"
    cmp "${dest##*/}" "$dest.pending"
    mv "$dest.pending" "$dest"
done
[ "$(newest)" = "$BOOT" ] || fail selector
echo PUBLISHED_20261213A
