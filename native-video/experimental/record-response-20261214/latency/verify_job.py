"""Replay commands in a temporary directory. No camera transport or native services."""
from candidate_latency import OUT,ROOT,build,between,once,sources
import subprocess,json,tempfile,time
from pathlib import Path

def make(sup):
    s=between(sup,'valid_pid() {','\n# PS =')+ '\n'
    s+=between(sup,'drive_number() {','drive_guard() {')
    s+=between(sup,'usb_mounted_rw() {','usb_quiescent() {')
    s+=between(sup,'sf() {','PHOTO_BOOT_READY=')
    s+=between(sup,'rec_route() {','job_done() {')
    s=s.replace('/proc/uptime','./uptime').replace('/system/etc/x2v/x2v_motion_storage_20261117a.sh','./stock.sh')
    s=s.replace('X2V_PRODUCT_MANAGED=1 X2V_FPS=$FPS X2V_GUI_MODE=overlay sh "$SESSION"','sh "$SESSION"')
    return r'''set -uf
LIVE=.; ROOT=.; RUN=.; PROD=.; LOG=./events
CLIPS=./clips; SESSION=./fallback.sh; CODEC=prores_raw
X2V_USB_MOUNTS_FILE=./mounts
FPS=$1; JOB=; JOB_KIND=; CMD_ID=host_case
log(){ printf '%s\n' "$*" >>events; }
timeout(){
  case "$2" in */x2v_s9state_*)
    [ "$3" = keys ] && [ -f typed ] && cat typed && return 0; return 1;;
  esac
  [ "$2" = odindb-send ] || return 1
  case "$6" in
  debug_options) cat policy ;;
  drive_mode,forward_input_events) cat snapshot ;;
  *) return 1;;
  esac
}
'''+s+r'''
IFS= read -r STL < status.json
start_job "$2" "$CODEC"
wait "$JOB"
'''

def simulate(parallel=False, candidate=None):
    s=candidate or build(parallel=parallel)
    if not parallel:assert (OUT/'supervisor.sh').read_text()==s
    base,_=sources()
    if candidate:
        # Only the idle-photo USB re-sample on video entry is new.
        # Reject changes to all other commands and safety handlers.
        prior='video_on) set_desired video; DETAIL=""; ENTER_FAILS=0; ENTER_AT=0'
        sample=prior+'''
            if [ "$S_SES" = down ] && [ -z "$JOB" ];then
                WAKE_USB_T=-10; wake_usb_sample
            fi;;'''
        if sample in s:
            base=once(base,prior+';;',sample)
    for start,end in [('command_in() {','thermal_ready() {'),
                      ('watch_thermal() {','resume_reset() {'),('watch_recording_error() {','converge() {')]:
        assert between(s,start,end)==between(base,start,end)
    worker=make(s)
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)
        def write(n,v):
            f=p/n;tmp=f.with_suffix('.pending')
            tmp.write_text(v+'\n');tmp.replace(f)
        def run(rate,cmd):
            return subprocess.Popen(['sh','job.sh',str(rate),cmd],cwd=p,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        def done(j,ok=True):
            try:out,err=j.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                j.kill();raise
            assert (j.returncode==0)==ok,(j.returncode,out,err)
        def observed(expected):
            for i in range(150):
                f=p/'command'
                if f.exists() and f.read_text().strip()==expected:return
                time.sleep(.005)
            raise AssertionError('missing '+expected+': '+str((p/'job-rec.out').read_text()))
        def status(seq,phase,clip,last=''):
            write('status.json',json.dumps(dict(schema=1,token='test',state=phase,seq_ack=seq,clip=clip,
                codec='prores_raw',error=0,written=1,last_clip=last,uptime_ms=139000),separators=(',',':')))
        write('job.sh',worker)
        write('fallback.sh','echo fallback > fallback; exit 91')
        write('uptime','139.55 23.56')
        write('stock.sh',r'''
x2v_new_prr_dir(){
  if read -r dest val < race && [ -n "$dest" ];then
    case "$dest" in session|service.pid|mounts|seq|fps) printf '%s\n' "$val" > "./$dest";; *) return 1;; esac
  fi
  printf '%s\n' "$CLIPS/.x2v-staging/X2V_PRR_20261214_120000"
}
x2v_publish_prr(){ echo "$1" > published; }
''')
        dest='./clips/.x2v-staging/X2V_PRR_20261214_120000'
        ok='drive_mode = E_DriveModes_SlowBurst(6)\nforward_input_events = E_CameraKeyOption_Override(3)'
        initial=dict(session='up',policy='debug_options = 0',snapshot=ok,seq='1',fps='30',
                     mounts='block /mnt/media_rw/ssd exfat rw,defaults 0 0',race='')
        initial['service.pid']='48'
        def fresh(**over):
            for k,v in {**initial,**over}.items():write(k,v)
            status(1,'idle','')
        for bad in [dict(policy='debug_options = 2097152'),dict(snapshot=ok.replace('SlowBurst(6)','Single(0)')),
                    dict(snapshot=ok.replace('Override(3)','None(0)')),dict(snapshot=ok+'\n'+ok),dict(snapshot=''),
                    dict(seq='0'),dict(mounts='block /mnt/media_rw/ssd exfat ro'),
                    *(dict(race=r) for r in ['service.pid 73','seq 2','fps 25','session down','mounts ro'])]:
            fresh(**bad);done(run(30,'rec'),False);assert not (p/'command').exists()
        for flag in ['drive-lost','shutdown-requested']:
            fresh();write(flag,'1');done(run(30,'rec'),False)
            assert not (p/'command').exists();(p/flag).unlink()
        if candidate:
            for payload in ['0 0 3','0 6 0','2097152 6 3','0 6 3 3','x 6 3','0 6 3\n0 6 3','']:
                fresh();write('typed',payload);done(run(30,'rec'),False)
                assert not (p/'command').exists()
            write('typed','0 6 3')
        for rate in (24,25,30):
            fresh(fps=str(rate))
            j=run(rate,'rec');observed('2 rec '+dest+' prores_raw')
            status(2,'recording',dest)
            done(j)
            assert (p/'job-rec.out').read_text().strip()==dest
            if 'prr.ticket' in worker:
                expected='host_case 48 2 '+dest+(' 139000 139' if 'START_TICK' in worker else '')
                assert (p/'prr.ticket').read_text().strip()==expected
                (p/'prr.ticket').unlink()
            j=run(rate,'stop');observed('3 stop')
            status(3,'finalizing',dest,'/previous')
            time.sleep(.13);assert j.poll() is None and not (p/'published').exists()
            status(3,'idle','',dest);done(j)
            assert (p/'published').read_text().strip()==dest
            (p/'published').unlink()
        assert not (p/'fallback').exists()
        fresh();done(run(30,'stop'),False);assert (p/'fallback').exists()
        print('PASS: 24/25/30 single owner; 14 refusal/race cases; matched final clip before publishing; legacy stop')
if __name__=='__main__':
    simulate()
    simulate(parallel=True)
