#!/system/bin/sh
set -eu
ROOT=${X2V_FIXTURE_ROOT:-}
CASE=$ROOT/blackbox/x2v-permanent-20261117q
. "$CASE/scripts/common.sh"
case "${1:-}" in
  unpublish)
    photo_ready
    case "$command_line" in *'/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh'*|*'/system/etc/x2v/x2v_video_supervisor_20261117b.sh'*) ;; *) fail unknown_supervisor;; esac
    verify_fallback
    if [ -e "$BOOT" ]; then
        require_hash "$BOOT" "$BOOT_SHA"
        [ "$(newest_boot)" = "$BOOT" ] || fail unexpected_boot_selector
        photo_ready
        mount -o remount,rw "$SYSTEM"
        trap 'rc=$?; trap - EXIT; mount -o remount,ro "$SYSTEM" || rc=1; exit "$rc"' EXIT
        rm "$BOOT"; sync
    fi
    [ "$(newest_boot)" = "$BASEBOOT" ] || fail fallback_boot_not_selected
    echo UNPUBLISHED_Q_BOOT_SWITCH_RUNTIME_TO_17B_PHOTO_BEFORE_CLEANUP
    ;;
  restore)
    require_b_runtime
    [ ! -e "$BOOT" ] && [ "$(newest_boot)" = "$BASEBOOT" ] || fail q_boot_still_selected
    verify_fallback
    require_hash "$BACKUP" "$OLD_SHA"
    require_unmapped /system/lib64/libx2v_vot30_dynamicrows_20261117q.so
    if [ -e "$QSO" ]; then require_hash "$QSO" "$QSO_SHA"; fi
    if [ -e "$STUB" ]; then require_hash "$STUB" "$STUB_SHA"; fi
    if [ -e "$OLD" ]; then require_hash "$OLD" "$OLD_SHA"; fi
    [ ! -e "$OLD.pending" ] || fail old_pending_exists
    require_b_runtime
    mount -o remount,rw "$SYSTEM"
    trap 'rc=$?; trap - EXIT; mount -o remount,ro "$SYSTEM" || rc=1; exit "$rc"' EXIT
    rm -f "$QSO" "$STUB"
    if [ ! -e "$OLD" ]; then
        free_bytes; rounded 186272
        [ "$free" -ge $((rounded_bytes + 131072)) ] || fail insufficient_restore_space
        cp "$BACKUP" "$OLD.pending"
        chmod 644 "$OLD.pending"; restorecon "$OLD.pending"
        require_hash "$OLD.pending" "$OLD_SHA"
        mv "$OLD.pending" "$OLD"
    fi
    require_hash "$OLD" "$OLD_SHA"
    sync
    echo RESTORED_G30_17B_BOOT_AND_PHOTO_RUNTIME
    ;;
  *) echo 'usage: rollback.sh unpublish|restore' >&2; exit 2;;
esac
