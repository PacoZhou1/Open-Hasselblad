#!/system/bin/sh
# Reversible archive of a single superseded 15-Oct trial, not the released TOF limits.
set -eu
old=/system/lib64/libx2v_explore_tofrebind_20261015.so
key=67f145bf41a53fd49bd0a268bcec66d7ea48947556d32118c8520d68c9491b6d
back=/blackbox/x2v-archive-20261215
save=$back/rebind.so
check(){ printf '%s  %s\n' "$key" "$1" |sha256sum -c - >/dev/null; }
grep -q ' /system .* ro,' /proc/mounts
for s in '"mode":"photo"' '"session":"down"' '"usb_hold":false' '"job_kind":""' '"photo_ready":true';do
    grep -Fq "$s" /tmp/x2v-product/state.json
done
[ -f "$old" ] && [ ! -L "$old" ] && [ ! -e "$old.pending" ] ||exit 1
check "$old"
if grep -lF "${old##*/}" /system/etc/x2v/*.sh /blackbox/x2v-shutter-*/*.sh /blackbox/x2v-shutter-*/runtime.sha /blackbox/x2v-input-release-20261212a/*.sh /blackbox/x2v-standby-20261209a/*.sh /blackbox/x2v-native-20261011/*.sh /proc/[0-9]*/maps 2>/dev/null|grep -q .;then echo referenced;exit 2;fi
mkdir "$back"
cp "$old" "$save"
chmod 600 "$save"
check "$save"
printf '%s  %s\n' "$key" "$old" >"$back/restore.sha"
sync
trap 'mount -o remount,ro /system || exit 10' EXIT
trap 'exit 128' INT HUP TERM
mount -o remount,rw /system
check "$save"
check "$old"
rm "$old"
sync
echo archived
