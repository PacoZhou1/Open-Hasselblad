#!/system/bin/sh
set -eu
ROOT=${X2V_FIXTURE_ROOT:-}
CASE=$ROOT/blackbox/x2v-permanent-20261117q
. "$CASE/scripts/common.sh"
require_b_runtime
verify_payload
verify_dependencies
[ "$(newest_boot)" = "$BASEBOOT" ] || fail unexpected_boot_selector
for f in "$QSO" "$QSO.pending" "$STUB" "$STUB.pending" "$BOOT" "$BOOT.pending"; do
    [ ! -e "$f" ] || fail "new_path_already_exists $f"
done
require_hash "$OLD" "$OLD_SHA"
[ "$(stat -c %s "$OLD")" = 186272 ] || fail old_size
[ "$(stat -c %h "$OLD")" = 1 ] || fail old_has_hardlinks
require_unmapped /system/lib64/libx2v_vot30_writerfix_20261117g.so
require_unmapped /system/lib64/libx2v_vot30_dynamicrows_20261117q.so
mkdir -p "$CASE/backups" "$QDIR"
if [ -e "$BACKUP" ]; then require_hash "$BACKUP" "$OLD_SHA"
else
    [ ! -e "$BACKUP.pending" ] || fail backup_pending_exists
    cp "$OLD" "$BACKUP.pending"
    require_hash "$BACKUP.pending" "$OLD_SHA"
    chmod 644 "$BACKUP.pending"
    mv "$BACKUP.pending" "$BACKUP"
fi
sync
# The test directory may already hold evidence. Never replace nonmatching files.
for name in session_q.sh supervisor_q.sh; do
    case "$name" in session_q.sh) sha=$SESSION_SHA;; *) sha=$SUP_SHA;; esac
    if [ -e "$QDIR/$name" ]; then require_hash "$QDIR/$name" "$sha"
    else
        [ ! -e "$QDIR/$name.pending" ] || fail blackbox_pending_exists
        cp "$PAYLOAD/blackbox/x2v-dynamicrows-20261117q/$name" "$QDIR/$name.pending"
        require_hash "$QDIR/$name.pending" "$sha"
        chmod 755 "$QDIR/$name.pending"
        mv "$QDIR/$name.pending" "$QDIR/$name"
    fi
done
free_bytes
rounded 206032; qneed=$rounded_bytes
rounded "$(stat -c %s "$PAYLOAD/system/etc/x2v/x2v_video_supervisor_20261117q.sh")"; stubneed=$rounded_bytes
rounded "$(stat -c %s "$PAYLOAD/system/etc/x2v/x2v_product_boot_20261117q.sh")"; bootneed=$rounded_bytes
blocks512=$(stat -c %b "$OLD")
case "$blocks512" in ''|*[!0-9]*) fail bad_old_allocation;; esac
need=$((qneed + stubneed + bootneed + 131072))
[ $((free + blocks512 * 512)) -ge "$need" ] || fail insufficient_space_before_retirement
require_b_runtime
require_unmapped /system/lib64/libx2v_vot30_writerfix_20261117g.so
retired=0; sysrw=0; completed=0
cleanup() {
    rc=$?
    trap - EXIT INT TERM HUP
    if [ "$completed" != 1 ] && [ "$sysrw" = 1 ]; then
        rm -f "$QSO.pending" "$QSO" "$STUB.pending" "$STUB"
        if [ "$retired" = 1 ] && [ ! -e "$OLD" ]; then
            if cp "$BACKUP" "$OLD.pending" && chmod 644 "$OLD.pending" && restorecon "$OLD.pending" && verify "$OLD.pending" "$OLD_SHA"; then
                mv "$OLD.pending" "$OLD" || echo ROLLBACK_OLD_RESTORE_FAILED >&2
            else echo ROLLBACK_OLD_RESTORE_FAILED >&2; fi
        fi
    fi
    if [ "$sysrw" = 1 ]; then mount -o remount,ro "$SYSTEM" || { echo REMOUNT_RO_FAILED >&2; rc=1; }; fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 128' INT TERM HUP
mount -o remount,rw "$SYSTEM"; sysrw=1
rm "$OLD"; retired=1
free_bytes
[ "$free" -ge "$need" ] || fail insufficient_space_after_retirement
cp "$PAYLOAD/system/lib64/libx2v_vot30_dynamicrows_20261117q.so" "$QSO.pending"
chmod 644 "$QSO.pending"; restorecon "$QSO.pending"
require_hash "$QSO.pending" "$QSO_SHA"
mv "$QSO.pending" "$QSO"
cp "$PAYLOAD/system/etc/x2v/x2v_video_supervisor_20261117q.sh" "$STUB.pending"
chmod 755 "$STUB.pending"; restorecon "$STUB.pending"
require_hash "$STUB.pending" "$STUB_SHA"
mv "$STUB.pending" "$STUB"
verify_installed_q
free_bytes
[ "$free" -ge $((131072 + bootneed)) ] || fail insufficient_publish_margin
printf 'STAGED %s %s\n' "$QSO_SHA" "$DEPS_SHA" > "$CASE/staged.pending"
mv "$CASE/staged.pending" "$CASE/staged"
sync
completed=1
echo STAGED_Q_WITH_17B_BOOT_UNCHANGED
