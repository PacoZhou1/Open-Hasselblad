from pathlib import Path
import subprocess,tempfile
here=Path(__file__).resolve().parent
policy=(here/'preview_ready.sh').read_text()
stub=r"""
uptime_s() { cat "$LIVE/tick"; }
sleep() { n=$(cat "$LIVE/tick"); echo $((n+1)) >"$LIVE/tick"; }
cancel_enter() { test "$case_id" = cancel; }
owned_pid() { printf '%s\n' "$pid_value"; }
log() { printf '%s\n' "$*" >>"$LIVE/log"; }
timeout() {
    [ "$*" = '5 odindb-send -s camera -m start_dcam_stream 2' ] || return 99
    : >"$LIVE/native-called"
    [ "$case_id" != reject ]
}
status_field() {
 case "$1" in
 raw_total) if [ "$case_id" = no_raw ];then echo 0;else echo 80;fi;;
 preview_seen)
     n=$(cat "$LIVE/tick")
     if [ "$case_id" = invalid ];then echo bad
     elif [ "$case_id" = existing ];then echo $((10+n))
     elif [ "$case_id" = stall_existing ];then echo 10
     elif [ "$case_id" = recovered ] && [ -e "$LIVE/native-called" ];then echo 3
     else echo 0
     fi;;
 esac
}
"""
tail='\nLIVE="$1"; case_id="$2"; VIEW="$3"; pid_value="$4"; TRIAL_VOT=1; ensure_owned_isp_preview 45\n'
cases=[
('existing','isp','45',0,False),('recovered','isp','45',0,True),
('absent','isp','45',1,True),('reject','isp','45',1,True),
('stall_existing','isp','45',1,False),('no_raw','isp','45',1,False),
('invalid','isp','45',1,False),('cancel','isp','45',1,False),
('wrong_owner','isp','46',1,False),('raw_preview','raw','45',0,False)]
for name,view,pid,expected,calls in cases:
 with tempfile.TemporaryDirectory() as d:
  p=Path(d);(p/'tick').write_text('0\n');(p/'vot-session-up').touch()
  r=subprocess.run(['sh','-c',policy+stub+tail,'test',d,name,view,pid])
  assert (r.returncode,(p/'native-called').exists())==(expected,calls),name
print(f'PASS {len(cases)} startup preview policy cases')
