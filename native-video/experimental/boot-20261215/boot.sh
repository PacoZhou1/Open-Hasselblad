#!/system/bin/sh
# Already launched by the product module. No change to vendor init or Weston.
PATH=/sbin:/system/sbin:/system/bin:/system/xbin
export PATH
chrt -o -p $$ 0 >/dev/null 2>&1 || exec /system/bin/sh @FALLBACK@
set -u
prior() { exec /system/bin/sh @FALLBACK@; }
read up rest </proc/uptime || exit 0
first=$up
end=$((${up%%.*}+60))
mounted() {
    while read -r dev dest more;do
        [ "$dest" != /blackbox ] || return 0
    done </proc/mounts
    return 1
}
until mounted;do
    read up rest </proc/uptime || prior
    [ "${up%%.*}" -lt "$end" ] || prior
    sleep .12
done
D=@ROOT@
[ ! -e /blackbox/x2v-native-20261011/product/disable ] || exit 0
# An unconfirmed cold boot cannot loop into the test image.
if [ ! -f "$D/boot-approved" ];then
    [ -f "$D/boot-once" ] && mv "$D/boot-once" "$D/boot-used" || prior
fi
read up rest </proc/uptime
echo "entry=$first mount=$up" >>"$D/boot-clock"
exec /system/bin/sh @STUB@
