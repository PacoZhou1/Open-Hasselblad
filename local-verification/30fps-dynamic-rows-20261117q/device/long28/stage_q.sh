#!/system/bin/sh
set -eu
old=/system/lib64/libx2v_vot24_histogram_20261117i.so
new=/system/lib64/libx2v_vot30_dynamicrows_20261117q.so
backup=/blackbox/x2v-dynamicrows-20261117q-long28/original17i24.so
payload=/blackbox/x2v-dynamicrows-20261117q-long28/new30.so
verify() { [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ]; }
verify "$old" 0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e
verify "$payload" 045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6
[ "$(stat -c %s "$payload")" = 206032 ]
[ ! -e "$new" ] && [ ! -e "$new.pending" ]
for p in $(pidof camera-service camera-gui);do ! grep -q -F "$old" /proc/$p/maps; ! grep -q -F "$new" /proc/$p/maps;done
cp "$old" "$backup"
verify "$backup" 0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e
printf '%s  original17i24.so
' 0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e >/blackbox/x2v-dynamicrows-20261117q-long28/original17i24.sha256
b=$(stat -f -c %S /system);a=$(stat -f -c %a /system)
need=$(( ((206032+b-1)/b)*b + 131072 ))
have=$(( a*b + ((197152+b-1)/b)*b ))
[ "$have" -ge "$need" ]
mount -o remount,rw /system
trap 'mount -o remount,ro /system' EXIT
rm "$old"
[ $(( $(stat -f -c %a /system)*b )) -ge "$need" ]
cp "$payload" "$new.pending"
chmod 644 "$new.pending"
restorecon "$new.pending"
verify "$new.pending" 045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6
mv "$new.pending" "$new"
echo STAGED_Q30_ORIGINAL_BACKUP_OK
