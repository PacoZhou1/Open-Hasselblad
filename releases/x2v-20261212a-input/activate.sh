#!/system/bin/sh
# stage installs versioned support files; publish selects them only after QA.
set -eu
CASE=/blackbox/x2v-permanent-20261212a
PAY=$CASE/payload
STATE=/tmp/x2v-product/state.json
G=/blackbox/x2v-native-20261011/gui-tracking-20261212a
R=/blackbox/x2v-input-release-20261212a
Q=/blackbox/x2v-standby-20261209a/supervisor.sh
SP=/system/etc/x2v/x2v_product_boot_20261209a.sh
BOOT=/system/etc/x2v/x2v_product_boot_20261212a.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261212a.sh
LIB=/system/lib64/libx2v_gui_motion_20261212a.so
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
need_space() {
    b=$(stat -f -c %S /system); a=$(stat -f -c %a /system)
    need=131072; for f in "$@"; do size=$(stat -c %s "$PAY$f"); need=$((need+(size+b-1)/b*b)); done
    [ $((a*b)) -ge "$need" ] || fail insufficient_space
}
copy_system() {
    f=$1; mode=$2
    [ ! -e "$f" ] && [ ! -e "$f.pending" ] || fail path_exists
    todo="$f $todo"; cp "$PAY$f" "$f.pending"; chmod "$mode" "$f.pending"; restorecon "$f.pending"
    sum=$(sha256sum "$PAY$f" | cut -d" " -f1)
    printf "%s  %s\n" "$sum" "$f.pending" | sha256sum -c - >/dev/null
    mv "$f.pending" "$f"
}
todo=""; rw=0; success=0
cleanup() {
    rc=$?; trap - EXIT INT TERM HUP
    if [ "$rw" = 1 ];then
        [ "$success" = 1 ] || for f in $todo;do rm -f "$f" "$f.pending";done
        sync
        mount -o remount,ro /system || { echo REMOUNT_READONLY_FAILED; rc=1; }
    fi
    exit "$rc"
}
cd "$CASE"; sha256sum -c payload.sha >/dev/null
current_photo; health
case "${1:-}" in
stage)
    case "$runtime" in *"$Q"*) ;; *) fail baseline_runtime;; esac
    [ ! -e "$G" ] && [ ! -e "$R" ] && [ ! -e "$LIB" ] && [ ! -e "$STUB" ] && [ ! -e "$BOOT" ] || fail version_paths_exist
    need_space "$LIB" "$STUB" "$BOOT"
    [ ! -e "$G.pending" ] && [ ! -e "$R.pending" ] || fail pending_stage
    cp -R "$PAY$G" "$G.pending"; cp -R "$PAY$R" "$R.pending"
    mv "$G.pending" "$G"; mv "$R.pending" "$R"
    sed -n 's/  payload\/blackbox\//  \/blackbox\//p' payload.sha | sha256sum -c - >/dev/null
    trap cleanup EXIT; trap 'exit 128' INT TERM HUP
    mount -o remount,rw /system; rw=1
    copy_system "$LIB" 644; copy_system "$STUB" 755
    success=1; echo STAGED_12A_BOOT_REMAINS_09A
    ;;
publish)
    case "$runtime" in *"$R/supervisor.sh"*) ;; *) fail candidate_runtime_required;; esac
    [ "$(cat "$CASE/qa-done")" = PASS ] || fail qa_missing
    for rate in 24 25 30; do
        [ -s "$CASE/physical-$rate.json" ] || fail physical_evidence_missing
    done
    sha256sum -c acceptance.sha >/dev/null || fail evidence_mismatch
    sed -n 's/  payload\//  \//p' payload.sha | sed "\\|  $BOOT\$|d" | sha256sum -c - >/dev/null
    need_space "$BOOT"
    trap cleanup EXIT; trap 'exit 128' INT TERM HUP
    mount -o remount,rw /system; rw=1
    copy_system "$BOOT" 755
    [ "$(newest)" = "$BOOT" ] || fail selector_not_updated
    success=1; echo PUBLISHED_20261212A
    ;;
*) fail unknown_action;;
esac
