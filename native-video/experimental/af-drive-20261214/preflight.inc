log(){ echo "$*" >&2; }
case "$1" in
    stock) [ ! -e "$GUARD_ORIG" ] && drive_preflight && drive_read || exit 10;;
    video) drive_guard || exit 11
        timeout 2 odindb-send -s camera -p forward_input_events | grep -qx 'forward_input_events = E_CameraKeyOption_Override(3)' || exit 12;;
    *) exit 2;;
esac
echo "policy=$dg_flags drive=$dg_value"
timeout 3 odindb-send -s camera -p drive_mode,enabled_drive_modes,forward_input_events,focus_mode,enabled_focus_modes,focus_area,object_detection,af_status,eshutter_current,do_exposure_active,stream_group,live_view_state
