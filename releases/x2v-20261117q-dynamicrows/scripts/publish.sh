#!/system/bin/sh
set -eu
ROOT=${X2V_FIXTURE_ROOT:-}
CASE=$ROOT/blackbox/x2v-permanent-20261117q
. "$CASE/scripts/common.sh"
# QA first activates the staged q supervisor and tests 24/25/30 plus photo.
require_q_runtime
verify_payload
verify_installed_q
[ "$(cat "$CASE/staged")" = "STAGED $QSO_SHA $DEPS_SHA" ] || fail no_completed_stage
[ "$(newest_boot)" = "$BASEBOOT" ] || fail unexpected_boot_selector
[ ! -e "$BOOT" ] && [ ! -e "$BOOT.pending" ] || fail q_boot_exists
free_bytes
rounded "$(stat -c %s "$PAYLOAD/system/etc/x2v/x2v_product_boot_20261117q.sh")"
[ "$free" -ge $((131072 + rounded_bytes)) ] || fail insufficient_publish_margin
require_q_runtime
sysrw=0; completed=0
cleanup() {
    rc=$?
    trap - EXIT INT TERM HUP
    if [ "$sysrw" = 1 ] && [ "$completed" != 1 ]; then rm -f "$BOOT.pending" "$BOOT"; fi
    if [ "$sysrw" = 1 ]; then mount -o remount,ro "$SYSTEM" || { echo REMOUNT_RO_FAILED >&2; rc=1; }; fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 128' INT TERM HUP
mount -o remount,rw "$SYSTEM"; sysrw=1
cp "$PAYLOAD/system/etc/x2v/x2v_product_boot_20261117q.sh" "$BOOT.pending"
chmod 755 "$BOOT.pending"; restorecon "$BOOT.pending"
require_hash "$BOOT.pending" "$BOOT_SHA"
mv "$BOOT.pending" "$BOOT"
require_hash "$BOOT" "$BOOT_SHA"
[ "$(newest_boot)" = "$BOOT" ] || fail boot_not_selected
free_bytes
[ "$free" -ge 131072 ] || fail insufficient_final_margin
sync
completed=1
echo PUBLISHED_Q_BOOT_RUNTIME_ALREADY_Q
