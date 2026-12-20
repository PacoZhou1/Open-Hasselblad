"""Evaluate shipped shell/QML functions unchanged with scripted time and no device."""
from pathlib import Path
import json, subprocess, tempfile
ROOT=Path(__file__).resolve().parents[3]
STAGE=ROOT/'local-verification/recovery-20261216'
SH=ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
def read(k):return (STAGE/'z8'/k).read_text()
def func(s,k):
    a=s.index('\n'+k+'() {')+1
    return s[a:s.index('\n}',a)+2]+'\n'
def exercise(s,extra,case):
    with tempfile.TemporaryDirectory()as tmp:
        code="""set -uf
now(){ NOW=$T; }
log(){ :; }
set_desired(){ DESIRED=$1; }
start_job(){ JOB_KIND=$1; JOB=122; }
wake_usb_sample(){ :; }
fast_wake_converge(){ return 1; }
boot_wait(){ return 1; }
usb_mounted_rw(){ return 0; }
six_start(){ return 1; }
RUN=$PWD; PROD=$PWD; LIVE=$PWD; GUARD_ORIG=$PWD/ledger
SIX_FIX=0 SIX_TRIED=0 BOOT_REPAIR=0 SHUTDOWN=0 JOB= JOB_KIND= PENDING_EXIT=0 PENDING_STOP=0
S_SES=down S_ST=idle BOOT_FAILURE=0 BOOT_PENDING=0 BOOT_PREF=done RESUME_POWER=active RESUME_POWER_AT=0
USB_PACKET_FRESH=0 USB_NATIVE_HOLD=0 USB_PROCESSING=0 USB_EXPORT=0 USB_PTP=0 USB_PROMPT=0 USB_LEND_HOLD=0
USB_HEARTBEAT=before USB_RESTORE_PHOTO=0 DESIRED=photo DETAIL= LAST= CMD_ID= PHOTO_BOOT_READY=1
PROMPT_WAIT=0 GUI_OK=1 ENTER_AT=0 FPS=30 ACTIVE_FPS=30 TEMP_STATUS=low
ENTER_FAILS=0 RESUME_BLOCK_REC=0 FAST_WAKE_PARK_AT=-1
""" + extra + func(s,'command_in') + func(s,'converge') + """
T=1
echo "abc video_on" >gui.cmd
command_in
""" + case + """
printf '%s|%s|%s|%s\\n' "$DESIRED" "$JOB_KIND" "$DETAIL" "$CMD_ID"
"""
        run=subprocess.run([SH],input=code,text=True,cwd=tmp,capture_output=True,timeout=3)
        assert run.returncode==0,run.stderr
        return run.stdout.strip().split('|')
def gate(s,extra):
    js=s.removeprefix('.pragma library')+"""
const assert=require('assert'), ref=begin("video","press1",0);
const v={schema:1,fresh:true,mode:"video",session:"up",raw_total:5,source_pid:105,backend_ready:true,
    job_kind:"",phase:"idle",command_id:"refresh2",mode_command_id:"press1",uptime:76};
const first=step(ref,v,true);
let next=step(ref,{...v,raw_total:17},true);
console.log(first.reason,next.reason,next.ready);
"""+extra
    return subprocess.run(['node'],input=js,text=True,capture_output=True,check=True).stdout.strip()
def baseline():
    s=read('supervisor.sh')
    for case in ['T=240;converge','USB_PACKET_FRESH=1;USB_NATIVE_HOLD=1;T=240;converge','USB_PACKET_FRESH=1;USB_PROCESSING=1;T=2;converge']:
        print('Z8',exercise(s,'',case))
    print('Z8',gate(read('ModeTransitionGate.js'),''))
if __name__=='__main__':baseline()

def verify():
    import switch
    s=switch.supervisor(read('supervisor.sh'))
    assert subprocess.run([SH,'-n'],input=s,text=True).returncode==0
    def play(case):
        return exercise(s,switch.code(),case)
    refresh='USB_PACKET_FRESH=1;USB_HEARTBEAT=new;RESUME_POWER_AT=2;T=2;'
    clear='T=5;USB_HEARTBEAT=confirmed;RESUME_POWER_AT=5;USB_PACKET_FRESH=1;'
    reasons={
       'USB_PACKET_FRESH=0':'checking','USB_HEARTBEAT=before':'checking',
       'USB_NATIVE_HOLD=1':'prompt','USB_PROMPT=1':'prompt','USB_LEND_HOLD=1':'storage',
       'USB_EXPORT=1':'storage','USB_PTP=1':'storage','USB_PROCESSING=1':'processing',
       'BOOT_PREF=waiting':'preferences','BOOT_PREF=running':'preferences',
       'BOOT_REPAIR=1':'drive','touch "$GUARD_ORIG"':'drive','GUI_OK=0':'controls',
       'RESUME_POWER=suspend':'power','TEMP_STATUS=high':'temperature',
       'usb_mounted_rw(){ return 1; }':'mount',
    }
    cases=0
    for blocker,reason in reasons.items():
        a=refresh+blocker+'; converge; [ "$MANUAL_REASON" = '+reason+' ] || exit 53; '
        assert play(a)==['video','','','abc'],blocker
        b=play(a+'T=14;RESUME_POWER_AT=14;converge')
        assert b[:2]==['photo',''] and b[2],(blocker,b)
        cases+=2
    assert play(refresh+'converge')==['video','enter','','abc']
    assert play('T=2;converge;'+clear+'converge')==['video','enter','','abc']
    assert play('echo "stop video_off" >gui.cmd;command_in;'+clear+'converge')==['photo','','','stop']
    assert play('echo "new catalog_refresh" >gui.cmd;command_in;[ "$MODE_COMMAND_ID" = abc ] || exit 33;'+clear+'converge')==['video','enter','','new']
    for cmd in ['SHUTDOWN=1','JOB_KIND=rec','S_SES=up','JOB_KIND=six','T=39']:
        assert play('JOB_KIND=enter;ENTER_SINCE=2;T=41;'+cmd+'; entry_expire')[0]=='video'
    assert play('JOB_KIND=enter;ENTER_SINCE=2;T=41; entry_expire')[:2]==['photo','enter']
    gate(switch.gate(read('ModeTransitionGate.js')), """
assert(!first.ready && next.ready);
for(const bad of [{mode_command_id:'old'},{fresh:false},{job_kind:'enter'},{backend_ready:false},
    {session:'down'},{source_pid:0},{phase:'error'}]) {
  let current=begin('video','press1',0);
  assert(!step(current,{...v,...bad},true).ready);
  assert(!step(current,{...v,raw_total:19,...bad},true).ready);
}
let r=begin('video','press1',0);
step(r,v,true);
assert(!step(r,{...v,source_pid:991,raw_total:28},true).ready);
assert(!step(r,{...v,source_pid:991,raw_total:28},true).ready);
let p={...v,mode:'photo',session:'down',backend_ready:false,photo_ready:false,source_pid:0};
assert(!step(r,p,true).ready);
assert(step(r,{...p,photo_ready:true,phase:'error'},true).target==='photo');
""")
    print('PASS',cases+10,'handoff cases; QML gate correlation, publisher and recovery')
if __name__=='__main__':verify()
