#!/system/bin/sh
# Test a new application executable in the same package location as the player.
set -eu
cd /blackbox/x2v-qa-1215six
hash=$1
src=field-auto6
case "$hash" in *[!a-f0-9]*)exit 1;;esac
[ "${#hash}" -eq 64 ]
dest=/system/bin/x2v_auto6_20261215${hash%????????????????????????????????????????????????????????}
[ "$(ls /system/etc/x2v/x2v_product_boot_*.sh|sort|tail -1)" = /system/etc/x2v/x2v_product_boot_20261215z6.sh ]
[ ! -e "$dest" ] && [ ! -e "$dest.pending" ] ||exit 2
printf '%s  %s\n' "$hash" "$src"|sha256sum -c - >/dev/null
grep -q ' /system .* ro,' /proc/mounts
[ "$(stat -f -c %a /system)" -gt 512 ]
for s in '"mode":"photo"' '"session":"down"' '"usb_hold":false' '"job_kind":""' '"photo_ready":true';do
    grep -Fq "$s" /tmp/x2v-product/state.json
done
clean(){ ret=$?;trap - EXIT INT HUP TERM;rm -f "$dest.pending";sync;mount -o remount,ro /system ||exit 10;exit "$ret"; }
mount -o remount,rw /system
trap clean EXIT
trap 'exit 4' HUP INT TERM
cp "$src" "$dest.pending"
chmod 755 "$dest.pending"
restorecon "$dest.pending"
cmp "$src" "$dest.pending"
mv "$dest.pending" "$dest"
restorecon "$dest"
cmp "$src" "$dest"
echo "$dest"
