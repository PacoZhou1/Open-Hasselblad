#!/bin/sh
# Run the unmodified packaged AF watcher inside an isolated mock camera.
set -eu
watch=$1
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
export X2V_AF_LIVE=$d X2V_AF_PROD=$d X2V_AF_PROC=$d
export PATH=$d:/bin:/usr/bin
owner=$$
mkdir "$d/$owner"
echo "$owner (mock) S 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 419" > "$d/$owner/stat"
echo "$owner" > "$d/service.pid"
echo up > "$d/session"
echo "abc/tap/1 $(date +%s)" > "$d/vot-owner"
echo '101.0 0' > "$d/uptime"
cat > "$d/sleep" <<'SH'
#!/bin/sh
d=$X2V_AF_LIVE
n=$(cat "$d/n")
n=$((n+1))
echo "$n" > "$d/n"
[ "$n" -lt 4 ] || touch "$d/video-afc.stop"
echo "$((101+n)) 0" > "$d/uptime"
SH
cat > "$d/timeout" <<'SH'
#!/bin/sh
d=$X2V_AF_LIVE
echo "$*" >> "$d/actions"
case "$6:$#" in
 system_state:*) echo 'system_state = E_SystemState_Active(1)';;
 focus_mode:8) [ "$8" = 4 ] || exit 19; echo 'E_FocusModes_Afc(4)' >"$d/focus";;
 find_focus:6|stop_session:6) :;;
 find_focus_active,*) for k in find_focus_active find_focus_extended_active stop_session_active start_session_active; do echo "$k = false"; done;;
 *drive_mode*)
    echo "drive_mode = E_DriveModes_$(cat "$d/drive")"
    echo "forward_input_events = E_CameraKeyOption_$(cat "$d/route")"
    echo "focus_mode = $(cat "$d/focus")"
    echo "enabled_focus_modes = $ALLOW"
    echo 'af_status = E_AutoFocusStatus_Idle(0)'
    echo 'exposure_status = E_ExposureStatus_None(0)'
    echo 'find_focus_active = false';;
 *) echo "bad mock: $*" >>"$d/errors";exit 17;;
esac
SH
chmod +x "$d/timeout" "$d/sleep"
run(){
    echo '101.0 0' > "$d/uptime"
    echo "$1" >"$d/af-context"; echo "E_FocusModes_$2" >"$d/focus"
    export ALLOW=$3
    echo "$4" >"$d/drive"; echo "$5" >"$d/route"
    echo 0 >"$d/n"; : >"$d/actions"
    rm -f "$d/drive-lost" "$d/video-afc.stop"
    sh "$watch" "$owner" >"$d/log" || { cat "$d/log"; exit 1; }
    [ ! -e "$d/errors" ] || { cat "$d/errors"; exit 1; }
}
normal='SlowBurst(6)'
key='Override(3)'
for focus in 'Man(8)' 'Afs(2)';do
    run viewfinder "$focus" '(10)' "$normal" "$key"
    if grep -qE 'focus_mode --| -m find_focus' "$d/actions";then exit 5; fi
    [ ! -f "$d/drive-lost" ]
done
run viewfinder 'Afs(2)' '(14)' "$normal" "$key"
[ "$(grep -c 'focus_mode -- 4' "$d/actions")" = 1 ]
grep -q 'AF_START' "$d/log"
run viewfinder 'Afc(4)' '(14)' "$normal" "$key"
grep -q 'AF_START' "$d/log"
for c in navigation 'tracking:abc/tap/1' viewfinder; do
    run "$c" 'Afc(4)' 14 'Continuous(1)' "$key"
    [ "$(cat "$d/drive-lost")" = "$owner" ] || { cat "$d/log"; exit 6; }
    run "$c" 'Afc(4)' 14 "$normal" 'None(0)'
    [ "$(cat "$d/drive-lost")" = "$owner" ] || { cat "$d/log"; exit 7; }
done
echo 'PASS: MF, AF-S, AF-C, drive & route loss in navigation, VOT and viewfinder'
