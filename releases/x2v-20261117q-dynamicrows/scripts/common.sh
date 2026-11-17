#!/system/bin/sh
# Sourced by the package actions. X2V_FIXTURE_ROOT is for offline host tests only.
set -eu
ROOT=${X2V_FIXTURE_ROOT:-}
if [ -n "$ROOT" ]; then
    [ "${X2V_FIXTURE_ONLY:-0}" = 1 ] || { echo fixture_guard >&2; exit 2; }
    PATH=${X2V_FIXTURE_PATH:?}; export PATH
else
    PATH=/sbin:/system/sbin:/system/bin:/system/xbin; export PATH
fi
CASE=$ROOT/blackbox/x2v-permanent-20261117q
PAYLOAD=$CASE/payload
SYSTEM=$ROOT/system
PROC=$ROOT/proc
STATE=$ROOT/tmp/x2v-product/state.json
QDIR=$ROOT/blackbox/x2v-dynamicrows-20261117q
OLD=$SYSTEM/lib64/libx2v_vot30_writerfix_20261117g.so
QSO=$SYSTEM/lib64/libx2v_vot30_dynamicrows_20261117q.so
STUB=$SYSTEM/etc/x2v/x2v_video_supervisor_20261117q.sh
BOOT=$SYSTEM/etc/x2v/x2v_product_boot_20261117q.sh
BASEBOOT=$SYSTEM/etc/x2v/x2v_product_boot_20261117b.sh
BACKUP=$CASE/backups/libx2v_vot30_writerfix_20261117g.so
OLD_SHA=356e55c96a75223d31bd18210b563dfbebe0162273e8fc10b9062f5e61e1f2e2
QSO_SHA=045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6
SESSION_SHA=61871ce9d8b32bbd7f088491f3d1b107e8e5299a00ed55b37d2580333682493f
SUP_SHA=5bedb4ccff1cb68f3b98eac3799bf24cdfc97d00963668e894b718369e52adac
STUB_SHA=93a3a193fd350c08cf065342e67a40d797a9f7b30945296a65c142ddfe971482
BOOT_SHA=5961e287647da32e0dd13a41056d15764182073fdfdc00d9e062d47679031347
DEPS_SHA=b2a3d9051cf99127661d115fb5c1ec33e60544bd79f8d403a0c9aa048c97b9c3
fail() { echo "FAIL $*" >&2; exit 1; }
verify() { [ -f "$1" ] && [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ]; }
require_hash() { verify "$1" "$2" || fail "hash_or_missing $1"; }
verify_dependencies() {
    require_hash "$CASE/dependencies.tsv" "$DEPS_SHA"
    [ ! -e "$CASE/dependencies-check.pending" ] || fail dependency_check_pending
    : > "$CASE/dependencies-check.pending"
    while read sha bytes dest; do
        [ -n "$sha" ] || continue
        case "$dest" in /system/*|/blackbox/*) ;; *) fail "bad_dependency_path $dest";; esac
        printf '%s  %s%s\n' "$sha" "$ROOT" "$dest" >> "$CASE/dependencies-check.pending"
    done < "$CASE/dependencies.tsv"
    if sha256sum -c "$CASE/dependencies-check.pending" > "$CASE/dependencies-check.log" 2>&1; then
        rm "$CASE/dependencies-check.pending"
    else
        rm "$CASE/dependencies-check.pending"
        fail dependency_batch_failed
    fi
}
verify_fallback() {
    require_hash "$BASEBOOT" 40d02a2e83cd7beeb9525ee3c804e4c99d73731bd5301e5d3772dce2ca6445e9
    require_hash "$SYSTEM/etc/x2v/x2v_video_supervisor_20261117b.sh" 6f7c6e3e25b21535b644b1d4195b25e260b8a76db985de4ef72479a34f0996ee
    require_hash "$SYSTEM/etc/x2v/x2v_video_session_20261117b.sh" 0d1daef57859a72d1df2fdc1530218642e693ce1d07d1275ea079b7c5d046448
    require_hash "$SYSTEM/lib64/libx2v_gui_motion_20261117b.so" d755004a000fe1e2aa9c2fe6865862b4508064c1a60fa4ccc8a4e904b2d67188
    require_hash "$ROOT/blackbox/x2v-native-20261011/gui-tracking-20261117n/main.qml" 5d04a194180fc16791cce8990b7c62d47f6c66229c04a6fca51430060c5db90b
    require_hash "$SYSTEM/etc/x2v/x2v_vot_preference_20261113b.sh" c11ac5ee82086aa26b572078dedc603b4e753c10918f6c65e55444f8d167570d
}
verify_payload() {
    require_hash "$PAYLOAD/system/lib64/libx2v_vot30_dynamicrows_20261117q.so" "$QSO_SHA"
    require_hash "$PAYLOAD/system/etc/x2v/x2v_video_supervisor_20261117q.sh" "$STUB_SHA"
    require_hash "$PAYLOAD/system/etc/x2v/x2v_product_boot_20261117q.sh" "$BOOT_SHA"
    require_hash "$PAYLOAD/blackbox/x2v-dynamicrows-20261117q/session_q.sh" "$SESSION_SHA"
    require_hash "$PAYLOAD/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh" "$SUP_SHA"
    [ "$(stat -c %s "$PAYLOAD/system/lib64/libx2v_vot30_dynamicrows_20261117q.so")" = 206032 ] || fail q_size
}
photo_ready() {
    [ -r "$STATE" ] || fail no_state
    state=$(cat "$STATE")
    case "$state" in *'"fresh":true'*'"mode":"photo"'*'"session":"down"'*) ;; *) fail not_fresh_photo_down;; esac
    case "$state" in *'"gui_ready":true'*'"job_kind":""'*'"photo_ready":true'*'"source_pid":0'*) ;; *) fail photo_not_ready;; esac
    pid=$(printf '%s\n' "$state" | sed -n 's/.*"supervisor_pid":\([0-9][0-9]*\).*/\1/p')
    case "$pid" in ''|0|1|*[!0-9]*) fail invalid_supervisor_pid;; esac
    [ -r "$PROC/$pid/cmdline" ] || fail supervisor_not_alive
    command_line=$(tr '\000' ' ' < "$PROC/$pid/cmdline")
}
require_b_runtime() {
    photo_ready
    case "$command_line" in *'/system/etc/x2v/x2v_video_supervisor_20261117b.sh'*) ;; *) fail current_supervisor_not_17b;; esac
}
require_q_runtime() {
    photo_ready
    case "$command_line" in *'/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh'*) ;; *) fail current_supervisor_not_q;; esac
}
require_unmapped() {
    # A mapped unlinked library retains its blocks, so scan all readable maps;
    # camera-service and camera-gui maps must additionally be readable.
    target=$1
    camera_pids=$(pidof camera-service 2>/dev/null) || fail camera_service_missing
    [ -n "$camera_pids" ] || fail camera_service_missing
    for p in $(pidof camera-service camera-gui 2>/dev/null); do
        [ -r "$PROC/$p/maps" ] || fail "camera_maps_unreadable $p"
    done
    for m in "$PROC"/[0-9]*/maps; do
        [ -r "$m" ] || continue
        if grep -F -q "$target" "$m"; then fail "still_mapped $m $target"; fi
    done
}
free_bytes() {
    block=$(stat -f -c %S "$SYSTEM")
    available=$(stat -f -c %a "$SYSTEM")
    case "$block:$available" in *[!0-9:]*) fail bad_statfs;; esac
    [ "$block" -gt 0 ] && [ "$block" -le 1048576 ] || fail bad_block_size
    free=$((available * block))
}
rounded() { rounded_bytes=$(( (($1 + block - 1) / block) * block )); }
newest_boot() { ls "$SYSTEM"/etc/x2v/x2v_product_boot_*.sh 2>/dev/null | LC_ALL=C sort | tail -n 1; }
verify_installed_q() {
    require_hash "$QSO" "$QSO_SHA"
    require_hash "$STUB" "$STUB_SHA"
    require_hash "$QDIR/session_q.sh" "$SESSION_SHA"
    require_hash "$QDIR/supervisor_q.sh" "$SUP_SHA"
    require_hash "$BACKUP" "$OLD_SHA"
}
