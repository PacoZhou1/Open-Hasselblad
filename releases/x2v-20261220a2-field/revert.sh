#!/system/bin/sh
# Withdraw this release only. Requires a normal reboot to reload 20261219a1.
set -eu
cd /blackbox/x2v-shutter-20261220a2
prev=/blackbox/x2v-shutter-20261219a1
old=/system/etc/x2v/x2v_product_boot_20261219a1.sh
new=/system/etc/x2v/x2v_product_boot_20261220a2.sh
newest() { ls /system/etc/x2v/x2v_product_boot_*.sh | LC_ALL=C sort | tail -1; }
sha256sum -c "$prev/runtime.sha" >/dev/null
cmp "$prev/payload$old" "$old"
stub=/system/etc/x2v/x2v_video_supervisor_20261219a1.sh
cmp "$prev/payload$stub" "$stub"
[ "$(newest)" = "$old" ] && { echo 20261219a1_selected;exit 0; }
[ "$(newest)" = "$new" ]
cmp "payload$new" "$new"
[ ! -e "$new.withdrawn" ]
grep -q ' /system .* ro,' /proc/mounts
if [ -f /tmp/x2v-product/state.json ];then
    grep -Eq '"phase":"(recording|starting|finalizing|stopping)"|"usb_hold":true' /tmp/x2v-product/state.json && exit 9
fi
trap 'mount -o remount,ro /system' EXIT
trap 'exit 128' HUP INT TERM
mount -o remount,rw /system
mv "$new" "$new.withdrawn"
sync
mount -o remount,ro /system
trap - EXIT HUP INT TERM
[ "$(newest)" = "$old" ]
echo 20261219a1_selected
