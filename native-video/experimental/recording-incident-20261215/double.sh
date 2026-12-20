#!/system/bin/sh
# Runs inside a unique evidence directory, only with user control released.
set -eu
base=$1
owner=$2
s=/tmp/x2v-product/state.json
l=/tmp/x2v-live
b=/blackbox/x2v-native-20261011
get(){ sed -n "s/.*\"$1\":\"\{0,1\}\([^,\"}]*\).*/\1/p" "${2:-$s}"; }
now(){ read up rest </proc/uptime;sec=${up%%.*}; }
note(){ now; echo "$up $*" >> "$root/events"; }
post(){ echo "$1" > "$b/gui-cmd.once";mv "$b/gui-cmd.once" "$b/gui-cmd";note "$1"; }
live(){
    [ "$(get mode)" = video ] && [ "$(get session)" = up ] && [ "$(get source_pid)" = "$owner" ] &&
    [ "$(get profile_id)" = raw_3920_2946_30 ] && [ "$(get usb_hold)" = false ]
}
safe(){
    live && [ "$(get fresh)" = true ] && [ "$(get backend_ready)" = true ] &&
    [ "$(get codec)" = prores_raw ] && [ -z "$(get job_kind)" ] &&
    [ "$(get state "$l/status.json")" = idle ] && [ ! -f "$l/drive-lost" ] &&
    [ ! -f /tmp/x2v-product/shutdown-requested ] || return 1
    timeout 3 odindb-send -s error -p active_error | grep -qx 'active_error = false' || return 1
    timeout 3 odindb-send -s storage -p export_storage_to_pc | grep -qx 'export_storage_to_pc = false' || return 1
    timeout 3 odindb-send -s system -p temperature_status | grep -Eq 'E_TemperatureStatus_(Low|Moderate)' || return 1
    sh "$base/preflight.sh" video >focus
}
waitfor(){
    now;lim=$((sec+$1))
    while live; do
        p=$(get phase)
        if [ "$p" = "$2" ] && [ -z "$(get job_kind)" ];then return 0;fi
        [ "$p" != error ] || return 1
        now;[ "$sec" -lt "$lim" ]||return 1;sleep .35
    done
    return 1
}
root=$(pwd)
owns=0
finish(){
    rc=$?;trap - EXIT INT TERM HUP;set +e
    if [ "$owns" = 1 ] && live;then
        case "$(get phase)" in
            starting|recording) post stoprec;waitfor 16 saved || {
                if live && [ "$(get phase)" = recording ] && [ -z "$(get job_kind)" ];then
                    echo "$(date +%s%N) stop" > /tmp/x2v-product/gui.cmd
                    waitfor 18 saved || note stop_unconfirmed
                fi
            };;
        esac
    fi
    cp "$s" "$root/status"
    tail -65 "$b/product/supervisor.log" > "$root/sup"
    cp "$b/video/video-afc.log" "$root/af"
    cp "$b/video/session.log" "$root/session"
    note "exit rc=$rc"
    echo "$rc" >"$root/status.rc"
    exit "$rc"
}
trap finish EXIT;trap 'exit 27' INT HUP TERM
for i in 1 2;do
    mkdir "$root/$i" && cd "$root/$i"
    safe || exit 5
    [ "$(get phase)" = idle ] || [ "$(get phase)" = saved ] || exit 6
    seq=$(get seq_ack "$l/status.json")
    cp "$l/status.json" pre
    note "try=$i seq_before=$seq"
    live && [ "$(get state "$l/status.json")" = idle ] || exit 9
    owns=1;post record
    waitfor 15 recording || exit 10
    [ "$(get seq_ack "$l/status.json")" -gt "$seq" ] || exit 11
    note "recording $i"
    if [ "$i" = 1 ];then sleep 3;else sleep 13;fi
    live && [ "$(get phase)" = recording ] || exit 12
    post stoprec
    waitfor 25 saved || exit 13
    owns=0;note "saved $i"
    cp "$l/status.json" saved
    clip=$(tail -1 "$b/product/job-stop.out")
    case "$clip" in /mnt/media_rw/ssd/X2V_RAW/X2V_PRR_*.mov) ;; *) exit 22;;esac
    echo "$clip" >clip
    n=${clip##*/};n=${n%.mov}
    cp "/mnt/media_rw/ssd/X2V_RAW/.x2v-meta/$n.json" meta.json
    tail -c 131072 "$clip" >tail
    stat -c %s "$clip" >size
    cp "$l/frame-evidence.jsonl" frames.jsonl
    grep -E 'X2V_DPC|X2V_QUALITY|X2V_RESIDENT (rec|clip_end)' "$b/video/service.log" >quality
    sh "$base/preflight.sh" video >end
    [ "$(get error meta.json)" = 0 ] || exit 14
    note "route_ok $i"
done
