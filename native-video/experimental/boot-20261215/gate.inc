# Start the expensive identity check beside native readiness, not after it.
# Nothing may take over before the stock image and the extension are verified.
gate_ok() {
    verify "$GUI" "$GUI_SHA" && verify "$LOADER" "$LOADER_SHA"
}
gate_ok &
gate_check=$!
now; gate_end=$((NOW+55))
until [ -S /tmp/wayland-0 ] && [ -f "@GUI@/main.qml" ] &&
      [ "$(getprop init.svc.camera-service)" = running ];do
    now; [ "$NOW" -lt "$gate_end" ] || { log boot_gate_timeout; exit 3; }
    sleep .15
done
log boot_services_present
# Photo preferences are recovered before either GUI takeover or sensor changes.
# Avoid launching an additional copy of the stock state client when no recovery
# is owed. Active is required before *any* graph change (see boot_wait).
if [ -e "$ROOT/video/vot-arbitrary-preference" ];then
    until timeout 2 odindb-send -s system -p system_state 2>/dev/null |
         grep -qx 'system_state = E_SystemState_Active(1)';do
        now; [ "$NOW" -lt "$gate_end" ] || { log boot_recover_timeout; exit 3; }
        sleep .20
    done
    timeout 15 sh /system/etc/x2v/x2v_vot_preference_20261113b.sh recover ||
        { log boot_preference_failed; exit 3; }
    [ ! -e "$ROOT/video/vot-arbitrary-preference" ] || exit 3
    log boot_preference_restored
fi
wait "$gate_check" || { log boot_identity_failed; exit 4; }
[ -f "$SESSION" ] || { log session_missing; exit 4; }
