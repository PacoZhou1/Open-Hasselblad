#!/system/bin/sh
# Single-owner trial: observe the product mailbox and recorder's own receipts.
set -eu
D=/tmp/x2v-product
L=/tmp/x2v-live
readfile() { data=; IFS= read -r data < "$1" || test -n "$data"; }
get() { v=${data#*\"$1\":}; test "$v" != "$data" || return 1; v=${v#\"}; v=${v%%[\",\}]*}; }
stamp() { read -r up idle < /proc/uptime; }
emit() { stamp; echo "$up $*"; }
ctrl() { echo "$token-$1 $1" >"$D/$token"; mv "$D/$token" "$D/gui.cmd"; emit "post $1"; }
readfile "$D/state.json"
get profile_id; test "$v" = raw_3920_2946_30
get phase; case "$v" in idle|saved) :;; *) exit 3;; esac
get job_kind; test -z "$v"
get source_pid; source=$v; test "$source" -gt 1
get usb_hold; test "$v" = false
get backend_ready; test "$v" = true
get mode; test "$v" = video
readfile "$D/af-context"; test "$data" = viewfinder
readfile "$L/status.json"
get state; test "$v" = idle
get encoder_ready; enc=$v
get seq_ack; seq=$((v+1))
get raw_total; total=$v
emit "armed source=$source seq=$seq encoder=$enc raw=$total"
stamp; token="latency$$"; until_at=$((${up%%.*}+16))
stop=0; prev=; ui=; timed=; reached=0
cleanup() {
    rc=$?
    trap - EXIT HUP TERM INT
    if test "$stop" = 0 && test -r "$D/state.json"; then
        if readfile "$D/state.json" && get source_pid && test "$v" = "$source" &&
           get command_id && test "$v" = "$token-start"; then ctrl stop;fi
    fi
    emit "exit $rc"
}
trap cleanup EXIT
trap 'exit 91' HUP INT TERM
ctrl start
while :; do
    stamp; test "${up%%.*}" -lt "$until_at" || exit 9
    readfile "$D/state.json"
    get source_pid; test "$v" = "$source"
    get command_id; id=$v
    get phase; phase=$v
    get job_kind; job=$v
    get frames; shown=$v
    get seconds; secs=$v
    if test "$phase:$job" != "$ui"; then
        ui=$phase:$job; emit "ui $ui frames=$shown sec=$secs id=$id"
    fi
    if test "$phase" = error; then exit 10;fi
    if test "$phase" = saved && test "$stop" = 1 && test -z "$job";then
        emit "saved $shown";exit 0
    fi
    readfile "$L/status.json"
    get state; state=$v
    get seq_ack; ack=$v
    get encoder_ready; ready=$v
    get written; count=$v
    get seconds; t=$v
    get raw_total; frames=$v
    if test "$state:$ack:$ready" != "$prev"; then
        prev=$state:$ack:$ready
        emit "recorder $prev written=$count sec=$t raw=$frames"
    fi
    readfile "$L/command"
    if test "$data" != "$timed";then timed=$data;emit "mail ${timed%% /*}"; fi
    if test "$ack" = "$seq" && test "$state" = recording && test "$count" -gt 0;then
        if test "$reached" = 0; then
            reached=1
            emit "first-observed written=$count sec=$t"
        fi
        if test "$stop" = 0 && test "$count" -ge 90;then
            test "$id" = "$token-start" || exit 12
            ctrl stop
            stop=1
            until_at=$((${up%%.*}+30))
        fi
    fi
    if test "$reached" = 0;then sleep .06;else sleep .2;fi
done
