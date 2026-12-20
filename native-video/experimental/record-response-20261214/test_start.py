"""Replay session and supervisor functions without device tools or camera writes."""
from candidate import OUT
import json, tempfile, subprocess, time, threading
from pathlib import Path

def part(s,a,b):
    i=s.index(a);return s[i:s.index(b,i+len(a))]
def run(s,d):
    return subprocess.run(['sh','-eu','-c',s],cwd=d,capture_output=True,text=True,timeout=4)
def require(proc):
    assert not proc.returncode, (proc.returncode,proc.stdout,proc.stderr)

def check():
    src=(OUT/'session.sh').read_text()
    sup=(OUT/'supervisor.sh').read_text()
    funcs=part(src,'drive_number()','drive_guard()')+part(src,'rec_route()','\nstop_clip()')
    funcs=funcs.replace('/proc/uptime','uptime')
    state=part(sup,'sf() {','PHOTO_BOOT_READY=')+part(sup,'publish() {','# The owned camera-service')
    template='''LIVE=.; RUN=.; LOG=log
log(){ echo "$*" >>log; }
now(){ NOW=109; }
timeout() {
  case "$6" in
  debug_options) cat policy;;
  drive_mode,forward_input_events) cat snapshot;;
  *) exit 22;;
  esac
}
x2v_new_prr_dir(){ echo /new; }
'''
    command=template+funcs+'\nrec prores_raw'
    publish=template+state+'''
S_SES=up; S_ST=recording; JOB_KIND=rec; READY=true; CODEC=prores_raw
DESIRED=video; ACTIVE_FPS=30; FPS=30; GUI_OK=1; RESUME_BLOCK_REC=0
FIRST_FRAME_LOGGED=0; START_SEQ=1; START_SOURCE=48; FAST_WAKE_PARK_AT=-1
USB_NATIVE_HOLD=0; USB_PACKET_FRESH=1; SUPERVISOR_PID=4
PROFILE=raw_3920_2946_30; DETAIL=; DURATION=300; TEMP_STATUS=low
USB_READY_TICKET=0; USB_WAIT_REASON=none; CMD_ID=new; PUB=
IFS= read -r STL < status.json
publish
cat state.json
'''
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        def save(k,t): (p/k).write_text(t+'\n')
        save('seq','1');save('session','up');save('uptime','101.0 0');save('service.pid','48')
        good='drive_mode = E_DriveModes_SlowBurst(6)\nforward_input_events = E_CameraKeyOption_Override(3)'
        for q,t in [(2097152,good),(0,good.replace('SlowBurst(6)','Single(0)')),
                    (0,good.replace('Override(3)','None(0)')),(0,good+'\n'+good),(0,'')]:
            save('policy','debug_options = '+str(q));save('snapshot',t)
            assert run(command,p).returncode==3 and not (p/'command').exists()
        save('snapshot',good)
        def reply(**kwargs):
            x=dict(schema=1,token='GROUP13_MODE21D30_PRR_AF_V1',state='recording',seq_ack=2,
                   clip='/new',codec='prores_raw',seconds=.18,raw_total=36,preview_gen=7,written=4,error=0)
            x.update(kwargs);save('status.tmp',json.dumps(x,separators=(',',':')))
            (p/'status.tmp').replace(p/'status.json')
        reply(seq_ack=1,clip='/previous')
        def feed():
            for i in range(200):
                if (p/'command').exists():break
                time.sleep(.004)
            assert (p/'command').read_text()=='2 rec /new prores_raw\n'
            time.sleep(.08);reply()
        thr=threading.Thread(target=feed);thr.start()
        r=run(command,p);thr.join();require(r)
        assert r.stdout.strip()=='/new' and 'record_ack seq=2' in (p/'log').read_text()
        for changes in ({'codec':'dng'},{'error':5},{'clip':'/previous'},{'state':'idle'}):
            reply(**changes)
            r=run(template+funcs+'\ns=2; d=/new;codec=prores_raw;rec_ack',p)
            assert r.returncode==2,(changes,r)
        for changes in ({'written':0},{'seq_ack':1},{'seq_ack':3},{'error':5},{'codec':'h264'},{'clip':''},{}):
            reply(**changes)
            r=run(publish,p); require(r)
            assert json.loads(r.stdout)['phase']==('starting' if changes else 'recording'),(changes,r.stdout)
        save('service.pid','53')
        r=run(publish,p);require(r);assert json.loads(r.stdout)['phase']=='starting'
        save('service.pid','48')
        for invalid in [publish.replace('START_SEQ=1','START_SEQ=abc'),
                    publish.replace('DESIRED=video','DESIRED=photo'),
                    publish.replace('USB_NATIVE_HOLD=0','USB_NATIVE_HOLD=1')]:
            r=run(invalid,p);require(r);assert json.loads(r.stdout)['phase']=='starting'
        stop=part(src,'stop_clip() {','for s in HUP')
        def finish():
            for _ in range(200):
                if (p/'command').read_text()=='3 stop\n':break
                time.sleep(.004)
            assert (p/'command').read_text()=='3 stop\n'
            reply(seq_ack=3,state='finalizing',last_clip='/previous')
            time.sleep(.15)
            reply(seq_ack=3,state='idle',clip='',last_clip='/new')
        reply()
        thr=threading.Thread(target=finish);thr.start()
        r=run(template+funcs+stop+'''
CLIPS=/clips
status_field(){ rx_field "$1"; echo "$VALUE"; }
uptime_s(){ echo 101; }
stop_clip''',p)
        thr.join();require(r)
        assert r.stdout.strip()=='/new',r
        assert 'stop_ack seq=3' in (p/'log').read_text()
        print('PASS: route rejection, delayed acknowledgement, wrong reply, initial zero, first commit, swapped PID')
if __name__=='__main__':check()
