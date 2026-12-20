#!/system/bin/sh
# Bounded user-like clip, never touches exposure, focus, drive, USB or boot.
set -eu
s=/tmp/x2v-product/state.json
cmd=/tmp/x2v-product/gui.cmd
b=/blackbox/x2v-native-20261011
l=/tmp/x2v-live
base=$1
seconds=$2
want=$3
rate=$4
get(){ sed -n "s/.*\"$1\":\"\{0,1\}\([^,\"}]*\).*/\1/p" "${2:-$s}"; }
now(){ read up rest </proc/uptime;sec=${up%%.*}; }
note(){ now; echo "$up $*" >> events; }
post(){ t=$(date +%s%N);printf "%s %s\n" "$t" "$1" > "$cmd.guard";mv "$cmd.guard" "$cmd";note "$1 id=$t"; }
view(){ [ "$(get mode)" = video ] && [ "$(get session)" = up ] && [ "$(get backend_ready)" = true ] && [ -z "$(get job_kind)" ]; }
photo(){ [ "$(get mode)" = photo ] && [ "$(get session)" = down ] && [ "$(get photo_ready)" = true ] && [ "$(get source_pid)" = 0 ] && [ -z "$(get job_kind)" ]; }
safe(){
    [ "$(get fresh)" = true ] && [ "$(get usb_hold)" = false ] && [ "$(get codec)" = prores_raw ] || return 1
    timeout 3 odindb-send -s error -p active_error | grep -qx 'active_error = false' || return 1
    timeout 3 odindb-send -s storage -p export_storage_to_pc | grep -qx 'export_storage_to_pc = false' || return 1
    timeout 3 odindb-send -s system -p temperature_status | grep -Eq 'E_TemperatureStatus_(Low|Moderate)' || return 1
}
waitfor(){ now;lim=$((sec+$1));shift;until "$@";do now;[ "$sec" -lt "$lim" ]||return 1;sleep .25;done; }
israte(){ [ "$(get profile_id)" = "raw_3920_2946_$rate" ]; }
phase(){ [ "$(get phase)" = "$1" ] && [ -z "$(get job_kind)" ]; }
doneorfailed(){ phase "$1" || [ "$(get phase)" = error ] || [ "$(get mode)" = photo ]; }
owns=0
collect(){
    cp "$s" status
    for n in session.log video-afc.log;do cp "$b/video/$n" . || :;done
    tail -60 "$b/product/supervisor.log" >sup
    [ ! -e "$l/status.json" ] || cp "$l/status.json" final
    grep -E 'X2V_DPC|X2V_QUALITY|X2V_RESIDENT (rec|clip_end)' "$b/video/service.log" >quality || :
}
finish(){
    rc=$?;trap - EXIT INT TERM HUP;set +e
    if [ "$owns" = 1 ] && [ "$(get mode)" = video ];then
        case "$(get phase)" in starting|recording) post stop;;esac
        waitfor 26 doneorfailed saved || :
    fi
    collect
    if [ "$want" != hold ] || [ "$rc" != 0 ];then
        if view;then
            case "$(get phase)" in idle|saved|error) post video_off;;esac
        fi
        if waitfor 48 photo;then note photo_returned;else rc=71;fi
    fi
    collect
    note "exit rc=$rc"
    echo "$rc" >rc
    exit "$rc"
}
case "$rate" in 24|25|30) ;; *) exit 42;;esac
[ "$seconds" -le 28 ] && [ "$seconds" -ge 4 ] || exit 41
tr '\000' ' ' </proc/"$(get supervisor_pid)"/cmdline | grep -Fq "$base/supervisor.sh"
safe || exit 40
if photo; then
 sh "$base/preflight.sh" stock >before
 trap finish EXIT;trap 'exit 12' INT HUP TERM
 israte || post "profile_raw_3920_2946_$rate"
 waitfor 8 israte
 post video_on
 waitfor 48 view || exit 5
else
 view && israte || exit 39
 trap finish EXIT;trap 'exit 12' INT HUP TERM
fi
note ready
pid=$(get source_pid)
[ "$pid" -gt 1 ] && [ "$(get raw_total)" -gt 0 ] || exit 8
[ "$(get preview_seen "$l/status.json")" -gt 1 ]
cp "$l/status.json" pre
sh "$base/preflight.sh" video >start-keys
note route_ok
if [ "$want" = hold ];then exit 0;fi
sleep 3
view && israte && [ "$(get source_pid)" = "$pid" ] || exit 9
case "$(get phase)" in saved|idle) ;; *) exit 18;;esac
safe || exit 21
owns=1
post start
waitfor 17 doneorfailed recording && phase recording || exit 11
note confirmed
sleep "$seconds"
view && phase recording && [ "$(get source_pid)" = "$pid" ] || exit 13
post stop
waitfor 26 doneorfailed saved && phase saved || exit 14
owns=0
note saved
cp "$l/status.json" saved
clip=$(tail -1 "$b/product/job-stop.out")
case "$clip" in /mnt/media_rw/ssd/X2V_RAW/X2V_PRR_*.mov) ;; *) exit 22;;esac
echo "$clip" >clip
n=${clip##*/};n=${n%.mov}
cp "/mnt/media_rw/ssd/X2V_RAW/.x2v-meta/$n.json" meta.json
tail -c 131072 "$clip" >tail
stat -c %s "$clip" >size
cp "$l/frame-evidence.jsonl" frames.jsonl
sh "$base/preflight.sh" video >end-keys
note end_keys_ok
