#!/system/bin/sh
set -eu
D=/blackbox/x2v-permanent-20261212b
Q=/blackbox/x2v-input-release-20261212a/supervisor.sh
R=/blackbox/x2v-input-release-20261212b/supervisor.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261212b.sh
S=/tmp/x2v-product/state.json
C=/tmp/x2v-product/gui.cmd
P=/blackbox/x2v-native-20261011/product
launched=0; result=INCOMPLETE
get() { sed -n "s/.*\"$1\":\"\{0,1\}\([^,\"}]*\).*/\1/p" "${2:-$S}"; }
now() { read t dummy </proc/uptime; NOW=${t%%.*}; }
log() { read t dummy </proc/uptime; printf "%s %s\n" "$t" "$*" >>"$D/qa-events"; chmod 644 "$D/qa-events"; }
command() { printf "%s %s\n" "$(date +%s%N)" "$1" >"$C.r"; mv "$C.r" "$C"; }
photo() { [ "$(get mode)" = photo ] && [ "$(get session)" = down ] && [ "$(get photo_ready)" = true ] && [ "$(get source_pid)" = 0 ] && [ -z "$(get job_kind)" ]; }
wait_photo() { now; end=$((NOW+48)); while ! photo; do now; [ "$NOW" -lt "$end" ] || return 1; sleep .4; done; }
ready() { [ "$(get mode)" = video ] && [ "$(get session)" = up ] && [ "$(get backend_ready)" = true ] && [ -z "$(get job_kind)" ]; }
write_result() { printf "%s\n" "$*" >"$D/qa-done.tmp"; chmod 644 "$D/qa-done.tmp"; mv "$D/qa-done.tmp" "$D/qa-done"; }
profile() { want="raw_3920_2946_$1"; command "profile_$want"; now; end=$((NOW+8));
    until [ "$(get profile_id)" = "$want" ]; do now; [ "$NOW" -lt "$end" ] || return 1;sleep .2;done;
}

cd "$D"
[ "$(cat runtime-test)" = READY ]
case "${1:-photo}" in
    resume) ready && [ "$(get phase)" = idle ] || exit 2;;
    photo) photo || exit 2;;
    *) exit 2;;
esac
[ "$(get usb_hold)" = false ]
lp=$(get supervisor_pid)
[ "$(get profile_id)" = raw_3920_2946_30 ] && [ "$(get codec)" = prores_raw ]
for i in $(seq 1 100); do [ ! -f "qa-go-$$" ] || break;sleep .1;done
[ -f "qa-go-$$" ] || exit 3
write_result RUNNING
cleanup() {
    rc=$?;trap - EXIT HUP INT TERM
    if [ "$result" != PASS ]; then
        log "capture failure rc=$rc rate=$rate phase=$(get phase)"
        if [ "$(get phase)" = recording ]; then command stop; fi
        now;end=$((NOW+25))
        while [ "$(get phase)" = recording ] || [ "$(get phase)" = finalizing ]; do now;[ "$NOW" -lt "$end" ]||break;sleep .25;done
        case "$(get phase)" in saved|idle|error) command video_off; wait_photo && profile 30 || : ;; esac
    fi
    write_result "$result"
}
rate=0
trap cleanup EXIT
trap 'exit 15' HUP INT TERM
for rate in 30 25 24;do
    timeout 4 odindb-send -s error -p active_error |grep -qx 'active_error = false'
    timeout 4 odindb-send -s storage -p export_storage_to_pc |grep -qx 'export_storage_to_pc = false'
    timeout 4 odindb-send -s system -p temperature_status |grep -Eq 'E_TemperatureStatus_(Low|Moderate)'
    if [ "$rate" = 30 ] && [ "${1:-photo}" = resume ]; then
        ready && [ "$(get phase)" = idle ] || exit 2
        log "resume $rate"
    else
        profile "$rate"; log "entry $rate"; command video_on
    fi
    now;end=$((NOW+50))
    until ready;do now;[ "$NOW" -lt "$end" ]||exit 6;sleep .3;done
    source=$(get source_pid); [ "$source" -gt 1 ]
    stat=/tmp/x2v-live/status.json
    colour=$(get preview_seen "$stat"); [ "$colour" -ge 3 ]
    capture=$(timeout 5 odindb-send -s camera -p exp_mode,forward_input_events)
    echo "$capture"|grep -q E_ExpMode_Manual
    echo "$capture"|grep -q "E_CameraKeyOption_Override(3)"
    cp "$stat" "$D/rate$rate-idle.json"; cp "$S" "$D/rate$rate-entry.json"
    runtime=$(tr "\000" " " </proc/"$lp"/cmdline)
    case "$runtime" in *"$R"*) ;; *) exit 19;; esac
    grep -q 'libx2v_gui_motion_20261212b.so' /proc/$(pidof camera-gui)/maps || exit 20
    grep -Fq "libx2v_quality$rate"_20261212b.so /proc/"$source"/maps
    now;limit=$((NOW+6))
    while [ "$(get preview_seen "$stat")" -le "$colour" ];do now;[ "$NOW" -lt "$limit" ]||exit 19;sleep .15;done
    log "record $rate"
    command start
    now;end=$((NOW+16))
    until [ "$(get phase)" = recording ];do now;[ "$NOW" -lt "$end" ]||exit 7;sleep .2;done
    sleep 3;command stop
    now;end=$((NOW+26))
    until [ "$(get phase)" = saved ] && [ -z "$(get job_kind)" ];do now;[ "$NOW" -lt "$end" ]||exit 8;sleep .25;done
    [ "$(get source_pid)" = "$source" ]
    clip=$(tail -n 1 "$P/job-stop.out")
    case "$clip" in /mnt/media_rw/ssd/X2V_RAW/X2V_PRR_*.mov) ;; *) exit 9;; esac
    name=${clip##*/}; name=${name%.mov}
    cp "/mnt/media_rw/ssd/X2V_RAW/.x2v-meta/$name.json" "$D/rate$rate-video.json"
    meta="$D/rate$rate-video.json"
    printf "%s\n" "$clip" >"$D/rate$rate-clip"; chmod 644 "$D"/rate*
    log "saved $rate frames=$(get frames "$meta") dropped=$(get dropped "$meta")"
    if [ -s /tmp/x2v-live/frame-evidence.jsonl ];then cp /tmp/x2v-live/frame-evidence.jsonl "$D/rate$rate-evidence.jsonl";fi
    [ "$(get fps "$meta")" = "$rate" ] && [ "$(get frames "$meta")" -ge 60 ] && [ "$(get error "$meta")" = 0 ] && [ "$(get lost "$meta")" = 0 ] && [ "$(get dropped "$meta")" = 0 ]
    grep 'X2V_DPC' /blackbox/x2v-native-20261011/video/service.log >"$D/rate$rate-dpc"
    grep -q 'X2V_DPC apply .*rc=0 .*mapped=[1-9]' "$D/rate$rate-dpc"
    command video_off;wait_photo
    now;limit=$((NOW+7))
    until timeout 4 odindb-send -s camera -p forward_input_events |grep -Eq 'None|Listen'; do now;[ "$NOW" -lt "$limit" ]||exit 21;sleep .25;done
    timeout 4 odindb-send -s camera -p forward_input_events | grep -Eq "None|Listen" || exit 21
    log "pass $rate colour=$colour"
done
profile 30
cp "$S" "$D/final-photo.json";chmod 644 "$D/final-photo.json"
result=PASS
