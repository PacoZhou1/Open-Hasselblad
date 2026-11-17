#!/system/bin/sh
# Independent bounded shell runner. No factorycamera-test RPC during ownership handoff.
set -u
CASE=/blackbox/x2v-dynamicrows-20261117q
STATE=/tmp/x2v-product/state.json
CMD=/tmp/x2v-product/gui.cmd
GUI=/blackbox/x2v-native-20261011/gui-cmd
BOOT=/system/etc/x2v/x2v_video_supervisor_20261117b.sh
K=$CASE/supervisor_q.sh
switched=0
result=FAIL
record_requested=0
cleanup_ok=0
now() { read up rest </proc/uptime; NOW=${up%%.*}; }
log() { read up rest </proc/uptime; printf '%s %s\n' "$up" "$*" >>$CASE/runner-events.log; }
val() {
 x2v_val_line=""
 IFS= read -r x2v_val_line <"${2:-$STATE}" || :
 case "$x2v_val_line" in *\"$1\":*) ;; *) return 0;;esac
 x2v_val_text=${x2v_val_line#*\"$1\":}
 x2v_val_text=${x2v_val_text%%,*}
 x2v_val_text=${x2v_val_text%%\}*}
 x2v_val_out=""
 while [ -n "$x2v_val_text" ];do
  x2v_val_ch=${x2v_val_text%"${x2v_val_text#?}"}
  x2v_val_text=${x2v_val_text#?}
  case "$x2v_val_ch" in '"'|[[:space:]]) ;; *) x2v_val_out=$x2v_val_out$x2v_val_ch;;esac
 done
 printf '%s' "$x2v_val_out"
}
snap() { cp "$STATE" $CASE/state.pending && chmod 644 $CASE/state.pending && mv $CASE/state.pending $CASE/state.json; }
owned_down() { [ "$(val mode)" = photo ] && [ "$(val photo_ready)" = true ] && [ "$(val session)" = down ] && [ "$(val source_pid)" = 0 ] && [ -z "$(val job_kind)" ]; }
wait_photo() { now; end=$((NOW+55)); while ! owned_down;do snap;now;[ "$NOW" -lt "$end" ] || return 1;sleep 1;done;snap; }
copylogs() { for n in service.log service.log.1 session.log session.log.1;do head -c 500000 /blackbox/x2v-native-20261011/video/$n >$CASE/$1-$n 2>/dev/null || true;chmod 644 $CASE/$1-$n;done; }
terminate_gui_task() {
 owned_down || return 1
 p=$(val supervisor_pid);tr '\000' ' ' </proc/$p/cmdline >$CASE/task-before-term.txt
 grep -q -E 'supervisor_q.sh|x2v_video_supervisor_20261117b.sh' $CASE/task-before-term.txt || return 1
 ids="$p $(pidof camera-gui 2>/dev/null)";kill -TERM $ids 2>/dev/null || true
 now;end=$((NOW+12))
 while [ -n "$(awk '$3 != "Z" {print $1}' $(for i in $ids;do echo /proc/$i/stat;done) 2>/dev/null)" ];do now;[ "$NOW" -lt "$end" ] || return 1;sleep .2;done
}
launch() { toybox nohup setsid sh "$1" >>$CASE/runtime-launch.log 2>&1 & launched=$!;now;end=$((NOW+40));while true;do snap;if [ "$(val supervisor_pid)" = "$launched" ] && [ "$(val gui_ready)" = true ] && owned_down;then return 0;fi;now;[ "$NOW" -lt "$end" ] || return 1;sleep .3;done; }
photo_cmd() { echo photo >$GUI; }
cleanup() {
 trap - EXIT INT TERM HUP
 log "cleanup_begin result=$result switched=$switched"
 ok=1
 if [ "$switched" = 1 ];then
  photo_cmd;wait_photo || ok=0
  if [ "$ok" = 1 ];then
   token=$(date +%s%N);echo "$token profile_raw_3920_2946_25" >$CMD
   now;end=$((NOW+8));while [ "$(val profile_id)" != raw_3920_2946_25 ];do now;[ "$NOW" -lt "$end" ] || { ok=0;break; };sleep .2;done
   [ "$ok" = 1 ] && terminate_gui_task || ok=0
  fi
 fi
 if [ "$ok" = 1 ];then sh $CASE/rollback_q.sh >$CASE/rollback-result.txt 2>&1 || ok=0;fi
 if [ "$ok" = 1 ] && [ "$switched" = 1 ];then launch "$BOOT" || ok=0;fi
 if [ "$ok" = 1 ];then wait_photo || ok=0;fi
 snap
 echo diagsnapshot$(date +%s%N) >$GUI
 sleep .6
 cp /tmp/x2v-product/gui-state.json $CASE/final-GUI.json 2>/dev/null || true
 cp "$STATE" $CASE/final-state.json
 chmod 644 $CASE/final-GUI.json $CASE/final-state.json $CASE/rollback-result.txt 2>/dev/null || true
 grep ' /system ' /proc/mounts >$CASE/final-mount.txt
 cp /proc/sys/kernel/random/boot_id $CASE/final-boot-id.txt
 log "cleanup_end ok=$ok result=$result"
 printf '{"result":"%s","cleanup_ok":%s,"source_entries":1,"recording_requested":%s}\n' "$result" "$ok" "$record_requested" >$CASE/done.json
 chmod 644 $CASE/*.json $CASE/*.txt $CASE/*.log 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 7' INT TERM HUP
now;end=$((NOW+15));while [ ! -f "$CASE/handoff.go" ];do now;[ "$NOW" -lt "$end" ] || exit 8;sleep .05;done
log gate_open
owned_down || exit 9
switched=1
terminate_gui_task || exit 10
launch "$K" || exit 11
log "k_photo_ready supervisor=$(val supervisor_pid)"
token=$(date +%s%N);echo "$token profile_raw_3920_2946_30" >$CMD
now;end=$((NOW+8));while [ "$(val profile_id)" != raw_3920_2946_30 ];do snap;now;[ "$NOW" -lt "$end" ] || exit 12;sleep .2;done
oldstamp=$(stat -c %Y /tmp/x2v-live/service.pid 2>/dev/null || true)
echo video >$GUI
log single30_video_entry_requested
now;end=$((NOW+55))
while true;do
 snap
 e=$(grep 'job_end enter rc=' /blackbox/x2v-native-20261011/product/supervisor.log | tail -n 1)
 case "$e" in *'rc=0'|*'rc=0 '*) ;; *'rc='*) log "first_enter_failure $e";copylogs firstfail;exit 13;;esac
 if head -n 2 /blackbox/x2v-native-20261011/video/service.log 2>/dev/null | grep -q "CANNOT LINK EXECUTABLE";then log native_link_failure;copylogs firstfail;exit 19;fi
 if [ "$(val phase)" = error ];then log state_error;copylogs firstfail;exit 14;fi
 case "$(val temperature_status)" in high|critical) log thermal_stop;exit 15;;esac
 stamp=$(stat -c %Y /tmp/x2v-live/service.pid 2>/dev/null || true)
 if [ -n "$stamp" ] && [ "$stamp" != "$oldstamp" ];then
  read p </tmp/x2v-live/service.pid
  [ -r /proc/$p/stat ] || { log "owned_pid_dead $p";copylogs firstfail;exit 16; }
 fi
 if [ "$(val mode)" = video ] && [ "$(val session)" = up ] && [ "$(val backend_ready)" = true ] && [ -z "$(val job_kind)" ];then break;fi
 now;[ "$NOW" -lt "$end" ] || { log enter_deadline;copylogs firstfail;exit 17; };sleep 1
done
p=$(val source_pid);log "source_ready pid=$p"
cat /proc/$p/stat >$CASE/owned-proc-stat.txt
cat /proc/$p/maps >$CASE/owned-maps.txt
for i in 0 1;do
 snap
 [ "$(val source_pid)" = "$p" ] && [ -r /proc/$p/stat ] || { log source_lost;copylogs firstfail;exit 18; }
 cp /tmp/x2v-live/exposure-raw.json $CASE/observed-raw-$i.json
 cp /tmp/x2v-live/status.json $CASE/observed-status-$i.json
 cp "$STATE" $CASE/observed-state-$i.json
 chmod 644 $CASE/observed-*.json
 [ "$i" = 0 ] && sleep 1
done
# Frozen witness must match before any recording; failure exits throughphoto rollback.
guard_pattern='X2V_STREAM_INFO .*action=init_property5_admitted .*current39=255 .*bits_read=1'
grep -E "$guard_pattern" /blackbox/x2v-native-20261011/video/service.log >$CASE/init-guard-witness.log || { log missing_initguard_witness;exit 20; }
raw0=$(val raw_total $CASE/observed-state-0.json);raw1=$(val raw_total $CASE/observed-state-1.json)
h0=$(val sequence $CASE/observed-raw-0.json);h1=$(val sequence $CASE/observed-raw-1.json)
[ "$raw1" -gt "$raw0" ] && [ "$h1" -gt "$h0" ] || { log raw_hist_not_advancing;exit 21; }
[ "$(cat /blackbox/x2v-native-20261011/product/raw-histogram.enabled)" = 1 ] || exit 22
cp /tmp/x2v-live/exposure-raw.json $CASE/pre-record-raw.json
read start_up rest </proc/uptime;printf '%s\n' "$start_up" >$CASE/record-request-uptime.txt
record_requested=1;record_bad=0;echo record >$GUI;log one_record_requested
now;record_end=$((NOW+24))
while true;do
 kill -0 "$p" 2>/dev/null || { log record_source_dead;copylogs firstfail;exit 23; }
 line="";IFS= read -r line </tmp/x2v-live/status.json || true
 case "$line" in *'"state":"error"'*) log record_native_error;copylogs firstfail;exit 24;;esac
 case "$line" in *'"error":0,'*) ;; *) log record_native_error_field;copylogs firstfail;exit 24;;esac
 case "$line" in *'"state":"recording"'*) break;;esac
 now;[ "$NOW" -lt "$record_end" ] || { log record_start_deadline;exit 26; };sleep .1
done
read observed_up rest </proc/uptime;printf '%s\n' "$observed_up" >$CASE/recording-observed-uptime.txt
log low_interference_sleep20_begin
sleep 20
# No val/sed/cp/SDK/status sampling occurs during the20second interval.
echo stoprec >$GUI;log normal_stoprec_requested
read stop_up rest </proc/uptime;printf '%s\n' "$stop_up" >$CASE/stop-request-uptime.txt
now;save_end=$((NOW+35))
while true;do
 kill -0 "$p" 2>/dev/null || { log stop_source_dead;copylogs firstfail;exit 27; }
 line="";IFS= read -r line </tmp/x2v-live/status.json || true
 case "$line" in *'"state":"error"'*) log stop_native_error;copylogs firstfail;exit 28;;esac
 case "$line" in *'"error":0,'*) ;; *) log stop_native_error_field;copylogs firstfail;exit 28;;esac
 case "$line" in *'"state":"idle"'*) break;;esac
 now;[ "$NOW" -lt "$save_end" ] || { log save_deadline;exit 29; };sleep .1
done
# Native resident saved state is idle, with last_frames/last_clip; GUI savedACK canfollow.
# Waitfor existingnormalGUIstop job to finish before reading itsclip path, usingread/caseonly.
now;save_end=$((NOW+12))
while true;do
 line="";IFS= read -r line <"$STATE" || true
 case "$line" in *'"phase":"error"'*) log supervisor_stop_error;exit 28;;esac
 case "$line" in *'"phase":"saved"'*'"job_kind":""'*|*'"job_kind":""'*'"phase":"saved"'*) break;;esac
 now;[ "$NOW" -lt "$save_end" ] || { log normal_stop_ACK_deadline;exit 29; };sleep .1
done
clip=$(tail -n 1 /blackbox/x2v-native-20261011/product/job-stop.out)
case "$clip" in /mnt/media_rw/ssd/X2V_RAW/*.mov) ;; *) log invalid_new_clip_path;exit 30;;esac
printf '%s\n' "$clip" >$CASE/clip-path.txt
stat -c %s "$clip" >$CASE/clip-size.txt
stem=${clip##*/};stem=${stem%.mov};folder=${clip%/*}
cp "$folder/.x2v-meta/$stem.json" $CASE/video.json
if [ -f /tmp/x2v-live/frame-timing.json ];then cp /tmp/x2v-live/frame-timing.json $CASE/frame-timing.json;fi
cp /tmp/x2v-live/frame-evidence.jsonl $CASE/frame-evidence.jsonl
cp /tmp/x2v-live/priority-evidence.jsonl $CASE/priority-evidence.jsonl
chmod 644 $CASE/priority-evidence.jsonl
grep -E "X2V_(FRAME|PRIORITY)_EVIDENCE saved" /blackbox/x2v-native-20261011/video/service.log >$CASE/evidence-save-log.txt
cat /proc/meminfo >$CASE/source-meminfo.txt
cat /proc/$p/status >$CASE/source-status.txt
# One poststop-only scheduling snapshot; no affinity/governor/cgroup changes.
{
 read sched_up rest </proc/uptime;printf 'post_stop_uptime=%s source_pid=%s\n' "$sched_up" "$p"
 found=0
 for commfile in /proc/$p/task/*/comm;do
  tname="";IFS= read -r tname <"$commfile" || continue
  case "$tname" in x2v-pool*)
   task=${commfile%/comm};tid=${task##*/};printf '\nTID=%s COMM=%s\n' "$tid" "$tname"
   while IFS= read -r line;do case "$line" in Name:*|Pid:*|Cpus_allowed:*) printf '%s\n' "$line";;Cpus_allowed_list:*) printf '%s\n' "$line";;esac;done <"$task/status"
   for f in stat schedstat cgroup;do printf '%s: ' "$f";cat "$task/$f";done
   found=$((found+1));;
  esac
 done
 printf 'pool_threads_found=%s\ncallback_TID=not_exported_not_guessed\n' "$found"
 for cpu in 0 1 2 3;do
  for f in cpu_capacity online cpufreq/scaling_cur_freq cpufreq/cpuinfo_max_freq;do
   file=/sys/devices/system/cpu/cpu$cpu/$f
   if [ -r "$file" ];then value="";IFS= read -r value <"$file" || true;printf 'cpu%s/%s=%s\n' "$cpu" "$f" "$value";else printf 'cpu%s/%s=UNAVAILABLE\n' "$cpu" "$f";fi
  done
 done
} >$CASE/scheduler-after-stop.txt 2>&1
chmod 644 $CASE/scheduler-after-stop.txt

chmod 644 $CASE/frame-evidence.jsonl $CASE/evidence-save-log.txt $CASE/source-meminfo.txt $CASE/source-status.txt
cp /tmp/x2v-live/status.json $CASE/post-record-status.json
cp /tmp/x2v-live/exposure-raw.json $CASE/post-record-raw.json
cp "$STATE" $CASE/post-record-state.json
ls "$folder/$stem"* "$folder/.x2v-meta/$stem"* >$CASE/clip-sidecars.txt 2>/dev/null || true
chmod 644 $CASE/*.json $CASE/*.txt $CASE/*.log 2>/dev/null || true
log saved_one_short_clip

copylogs observed
logcat -d -v threadtime --pid=$p 2>&1 | head -c 500000 >$CASE/owned-existing-logcat.txt
chmod 644 $CASE/owned-*.txt
[ "$record_bad" = 0 ] && result=PASS || result=FAIL_CONTINUITY
log observation_complete
exit 0
