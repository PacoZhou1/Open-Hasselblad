#!/system/bin/sh
# stage installs versioned support files; publish selects them only after QA.
set -eu
CASE=/blackbox/x2v-permanent-20261118r
PAY=$CASE/payload
STATE=/tmp/x2v-product/state.json
G=/blackbox/x2v-native-20261011/gui-tracking-20261118r
R=/blackbox/x2v-shotpreview-20261118r
Q=/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh
SP=/system/etc/x2v/x2v_product_boot_20261117q.sh
BOOT=/system/etc/x2v/x2v_product_boot_20261118r.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261118r.sh
LIB=/system/lib64/libx2v_gui_motion_20261118r.so
fail() { echo "FAIL $*" >&2; exit 1; }
current_photo() {
    v=$(cat "$STATE")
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
    cp -R "$PAY$G" "$G.pending"; cp -R "$PAY$R" "$R.pending"
    mv "$G.pending" "$G"; mv "$R.pending" "$R"
    sed -n 's/  payload\/blackbox\//  \/blackbox\//p' payload.sha | sha256sum -c - >/dev/null
    trap cleanup EXIT; trap 'exit 128' INT TERM HUP
    mount -o remount,rw /system; rw=1
    copy_system "$LIB" 644; copy_system "$STUB" 755
    success=1; echo STAGED_R_BOOT_REMAINS_Q
    ;;
publish)
    case "$runtime" in *"$R/supervisor_r.sh"*) ;; *) fail r_runtime_required;; esac
    [ "$(cat "$CASE/qa-done")" = PASS ] || fail qa_missing
    [ -r "$CASE/physical-25-acceptance.json" ] || fail physical_25_evidence_missing
    sed -n 's/  payload\//  \//p' payload.sha | sed "\\|  $BOOT\$|d" | sha256sum -c - >/dev/null
    need_space "$BOOT"
    trap cleanup EXIT; trap 'exit 128' INT TERM HUP
    mount -o remount,rw /system; rw=1
    copy_system "$BOOT" 755
    [ "$(newest)" = "$BOOT" ] || fail selector_not_updated
    success=1; echo PUBLISHED_R
    ;;
*) fail unknown_action;;
esac
