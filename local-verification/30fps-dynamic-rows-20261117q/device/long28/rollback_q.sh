#!/system/bin/sh
set -eu
old=/system/lib64/libx2v_vot24_histogram_20261117i.so
new=/system/lib64/libx2v_vot30_dynamicrows_20261117q.so
backup=/blackbox/x2v-dynamicrows-20261117q-long28/original17i24.so
verify() { [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ]; }
for p in $(pidof camera-service camera-gui);do ! grep -q -F "$new" /proc/$p/maps;done
if [ -e "$old" ];then verify "$old" 0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e;fi
if [ ! -e "$old" ];then verify "$backup" 0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e;fi
mount -o remount,rw /system
trap 'mount -o remount,ro /system' EXIT
rm -f "$new" "$new.pending"
if [ ! -e "$old" ];then
 cp "$backup" "$old.pending"
 chmod 644 "$old.pending"
 restorecon "$old.pending"
 verify "$old.pending" 0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e
 mv "$old.pending" "$old"
fi
verify "$old" 0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e
echo RESTORED_I24_REMOVED_Q30
