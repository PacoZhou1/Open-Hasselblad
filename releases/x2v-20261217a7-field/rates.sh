#!/system/bin/sh
# One bounded, software-triggered check per band. No exposure or lens settings.
set -eu
D=/blackbox/x2v-shutter-20261217a7
cd "$D"
s=/tmp/x2v-product/state.json
live=/tmp/x2v-live/status.json
c=/tmp/x2v-product/gui.cmd
b=/blackbox/x2v-native-20261011
p=$b/product
get(){ sed -n "s/.*\"$1\":\"\{0,1\}\([^,\"}]*\).*/\1/p" "${2:-$s}"; }
now(){ read t rest </proc/uptime;sec=${t%%.*}; }
log(){ now;echo "$t $*" >> qa-events; }
post(){ echo "$(date +%s%N) $1" > "$c.check";mv "$c.check" "$c";log "$1"; }
photo(){ [ "$(get session)" = down ] && [ "$(get mode)" = photo ] && [ "$(get photo_ready)" = true ] && [ -z "$(get job_kind)" ]; }
ready(){ [ "$(get session)" = up ] && [ "$(get mode)" = video ] && [ "$(get backend_ready)" = true ] && [ -z "$(get job_kind)" ]; }
until_true(){ now;end=$((sec+$1));shift;until "$@";do now;[ "$sec" -lt "$end" ]||return 1;sleep .25;done; }
phase(){ [ "$(get phase)" = "$1" ] && [ -z "$(get job_kind)" ]; }
rate_match(){ [ "$(get profile_id)" = "raw_3920_2946_$rate" ]; }
health(){
    [ "$(get usb_hold)" = false ] && [ "$(get fresh)" = true ] && [ "$(get codec)" = prores_raw ] || return 1
    timeout 3 odindb-send -s error -p active_error | grep -qx 'active_error = false' || return 1
    timeout 3 odindb-send -s storage -p export_storage_to_pc | grep -qx 'export_storage_to_pc = false' || return 1
    timeout 3 odindb-send -s system -p temperature_status | grep -Eq 'E_TemperatureStatus_(Low|Moderate)' || return 1
    timeout 3 odindb-send -s system -p battery_status | grep -qx 'battery_status = E_BatteryStatus_Normal(0)' || return 1
}
finish(){
    rc=$?;trap - EXIT HUP INT TERM
    if [ "$rc" != 0 ];then
        log "check failed rate=$rate rc=$rc phase=$(get phase)"
        if [ "$record" = 1 ];then
            case "$(get phase)" in
                starting|recording) post stop;;
            esac
            now;lim=$((sec+25))
            while :;do case "$(get phase)" in starting|recording|stopping|finalizing) ;;*) break;;esac
                now; [ "$sec" -lt "$lim" ] || break;sleep .3
            done
        fi
        if ready;then
            case "$(get phase)" in saved|idle|error) post video_off;until_true 45 photo || :;;esac
        fi
        if photo && [ "$(get profile_id)" != raw_3920_2946_30 ];then post profile_raw_3920_2946_30;fi
        echo "FAILED $rate $rc" >qa-done
    fi
    exit "$rc"
}
record=0
rate=0
[ "$(cat runtime-test)" = READY ]
[ "$(get profile_id)" = raw_3920_2946_30 ]
[ ! -e qa-done ]
photo && health || exit 2
tr '\000' ' ' </proc/"$(get supervisor_pid)"/cmdline | grep -Fq "$D/supervisor.sh"
grep -Fq /system/lib64/libx2v_gui_motion_20261217a7.so /proc/$(pidof camera-gui)/maps
unit=$(stat -f -c %S /mnt/media_rw/ssd)
free=$(stat -f -c %a /mnt/media_rw/ssd)
[ "$unit" -ge 1024 ] && [ "$((unit%1024))" = 0 ] && [ "$free" -gt "$((50331648/(unit/1024)))" ] || exit 52
sh ./preflight.sh stock >before-drive
grep -qx 'drive_mode = E_DriveModes_Single(0)' before-drive
before(){
    timeout 4 odindb-send -s camera -p sv_selected,exp_mode,av_selected,focus_mode,object_detection,focus_area,drive_mode,do_exposure_active,forward_input_events | sort
}
before >before-user
echo RUNNING >qa-done
trap finish EXIT
trap 'exit 15' HUP INT TERM
for rate in 24 25 30;do
    health || exit 3
    photo || exit 4
    post "profile_raw_3920_2946_$rate"
    until_true 10 rate_match || exit 6
    post video_on
    until_true 50 ready || exit 7
    log "up $rate"
    mysource=$(get source_pid)
    grep -Fq "X2V_CAPTURE owner=$mysource isolated=1" "$b/video/service.log" || exit 44
    phase idle && rate_match && health || exit 8
    pid=$(get source_pid)
    case "$pid" in ''|0|1|*[!0-9]*) exit 9;;esac
    grep -Fq "/system/lib64/libx2v_quality${rate}_20261217a7.so" /proc/"$pid"/maps
    [ "$(cat /tmp/x2v-live/fps)" = "$rate" ]
    sh ./preflight.sh video >"rate$rate-focus"
    [ "$(cat "$b/video/drive-before-video")" = slow6:0 ]
    raw=$(get raw_total "$live");colour=$(get preview_seen "$live")
    [ "$colour" -ge 3 ]
    advance(){ [ "$(get raw_total "$live")" -gt "$raw" ] && [ "$(get preview_seen "$live")" -gt "$colour" ]; }
    until_true 6 advance || exit 13
    cp "$live" "rate$rate-pre"
    record=1;post start
    until_true 16 phase recording || exit 14
    log "confirmed $rate"
    # Cover the reported ~7s stop and the separate 36s idle failure.
    if [ "$rate" = 30 ];then hold=18;else hold=6;fi
    now;to=$((sec+hold))
    while [ "$sec" -lt "$to" ];do
        [ "$(get phase)" = recording ] || exit 15
        sleep .75;now
    done
    [ "$(get phase)" = recording ] || exit 15
    post stop
    until_true 25 phase saved || exit 16
    record=0;log "saved $rate"
    [ "$(get source_pid)" = "$pid" ]
    clip=$(tail -n1 "$p/job-stop.out")
    case "$clip" in /mnt/media_rw/ssd/X2V_RAW/X2V_PRR_*.mov) ;; *) exit 18;;esac
    name=${clip##*/};name=${name%.mov}
    meta="rate$rate-video.json"
    cp "$live" "rate$rate-saved"
    cp "/mnt/media_rw/ssd/X2V_RAW/.x2v-meta/$name.json" "$meta"
    printf "%s\n" "$clip" >"rate$rate-clip"
    stat -c %s "$clip" >"rate$rate-size"
    tail -c 131072 "$clip" >"rate$rate-tail"
    cp /tmp/x2v-live/frame-evidence.jsonl "rate$rate-evidence"
    grep -E 'X2V_DPC|X2V_QUALITY|X2V_BODY' "$b/video/service.log" >"rate$rate-quality"
    cp "$b/video/video-afc.log" "rate$rate-watch"
    cp "$b/video/session.log" "rate$rate-session"
    sh ./preflight.sh video >"rate$rate-end"
    [ "$(get fps "$meta")" = "$rate" ] && [ "$(get frames "$meta")" -ge 60 ] && [ "$(get error "$meta")" = 0 ] && [ "$(get lost "$meta")" = 0 ] && [ "$(get dropped "$meta")" = 0 ] || exit 20
    post video_off
    until_true 48 photo || exit 22
    sh ./preflight.sh stock >"rate$rate-restore"
    grep -qx 'drive_mode = E_DriveModes_Single(0)' "rate$rate-restore"
    grep -Eq '^forward_input_events = E_CameraKeyOption_(None|Listen)' "rate$rate-restore"
    log "restored $rate"
done
before >after-user
cmp before-user after-user
photo && health || exit 23
echo PASS >qa-done
