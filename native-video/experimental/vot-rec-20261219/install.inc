G=/blackbox/x2v-native-20261011/gui-startup-20261219a1
LIB=/system/lib64/libx2v_gui_motion_20261219a1.so
A=/blackbox/x2v-shutter-20261217a7
cd "$D"
current_photo
health
case "$runtime" in *"$A/supervisor.sh"*) ;; *) fail owner;; esac
[ "$(cat "$A/boot-approved")" = "$A" ] || fail parent
sha256sum -c "$A/runtime.sha" >/dev/null || fail fallback
sha256sum -c payload.sha >/dev/null || fail transfer
test ! -e "$G" && test ! -e "$D/supervisor.sh" || fail exists
test ! -e /blackbox/x2v-native-20261011/video/drive-before-video || fail capture
need=1048576
for f in "$LIB" "$STUB" "$BOOT";do
    [ ! -e "$f" ] && [ ! -e "$f.pending" ] || fail exists
    need=$((need+8192+$(stat -c %s "payload$f")))
done
[ "$(( $(stat -f -c %a /system) * $(stat -f -c %S /system) ))" -gt "$need" ] || fail space
mv "payload$G" "$G"
mv "payload$D/supervisor.sh" "$D/supervisor.sh"
echo "$D" >boot-once
trap 'mount -o remount,ro /system || exit 88' EXIT
trap 'exit 9' INT TERM HUP
mount -o remount,rw /system
for f in "$LIB" "$STUB" "$BOOT";do
    cp "payload$f" "$f.pending"
    chmod 755 "$f.pending"
    restorecon "$f.pending"
    cmp "payload$f" "$f.pending"
    if [ "$f" = "$BOOT" ]; then
        sha256sum -c runtime.sha >/dev/null || fail runtime
        current_photo
    fi
    mv "$f.pending" "$f"
    restorecon "$f"
    cmp "payload$f" "$f"
done
sync
[ "$(newest)" = "$BOOT" ] || fail not_selected
echo OK
