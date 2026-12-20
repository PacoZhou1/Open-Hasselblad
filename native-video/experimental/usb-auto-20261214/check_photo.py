"""Replay the real idle-photo/prompt gap with the packaged shell state machine."""
import json, subprocess, tempfile
from pathlib import Path
from candidate import ROOT, photo_observer
from dialog import patch_supervisor

base=ROOT/'local-verification/remaining-20261214'
j=base/'20261214j'
trial=base/'trial-j'
origin=(j/'supervisor.sh').read_text()
fixed=photo_observer(origin)
if (trial/'usbk/supervisor.sh').exists():
    assert fixed.replace('/x2v-shutter-20261214j/session.sh','/x2v-shutter-20261214j/usbk/session.sh')==(trial/'usbk/supervisor.sh').read_text()

def replay(source):
    dialog='PHOCUS_ID=0' in source
    part=source[source.index('USB_NATIVE_HOLD=0'):source.index('JOB=""; JOB_KIND=')]
    part=part.replace('/sys/class/udc/f9800000.usb/state','"$RUN/link"')
    part=part.replace('stamp=$(date +%s%N | cut -c1-16)','stamp=$NOW')
    header='''
set -u
PROD=$1; RUN=$1; S_ST=idle; JOB_KIND=; S_SES=down; DESIRED=photo; FAST_WAKE_PARK_AT=-1
BG_PID=1; BG_PS=x
log(){ :; }
reap_bg(){ return 0; }
bg(){ "$@"; }
now(){ :; }
export NOW
export PATH="$RUN:$PATH"
'''
    provider='''#!/bin/sh
case "$4" in
  error) echo "active_error = $PROMPT";;
  storage) printf "export_storage_to_pc = %s\\nptp_mode_enabled = false\\nstorage_processing_counter = 0\\nformat_active = false\\nremove_active = false\\n" "$LENT";;
  *) exit 5;;
esac
'''
    steps='''
export PROMPT=false LENT=false
usb_mounted_rw(){ return 0; }
tick(){
    NOW=$1; PROMPT=$2
    usb_gate
    printf "%s %s %s %s %s\\n" "$1" "$USB_NATIVE_HOLD" "$USB_PACKET_FRESH" "$USB_WAIT_REASON" "$USB_HEARTBEAT"
}
echo 'not attached' >"$RUN/link"
echo 1 >"$PROD/auto-phocus.enabled"
tick 1 false
echo configured >"$RUN/link"
tick 3 true
tick 4 false
tick 9 false
echo 'not attached' >"$RUN/link"
tick 10 false
echo configured >"$RUN/link"
tick 12 true
LENT=true; tick 13 false
tick 19 false
LENT=false; tick 20 false
tick 21 false
tick 27 false
echo 0 >"$PROD/auto-phocus.enabled"
echo 'not attached' >"$RUN/link"
tick 28 false
echo configured >"$RUN/link"
tick 29 true
'''
    if dialog:
        confirm=source[source.index('    usb_confirm=0;'):source.index('    usb_held=false;')]
        steps=steps.replace('    usb_gate', '    usb_gate\n'+confirm).replace(
            '%s %s %s %s %s\\n','%s %s %s %s %s %s %s\\n').replace(
            '"$USB_HEARTBEAT"','"$USB_HEARTBEAT" "$usb_confirm" "$usb_busy_id"')
        steps=steps.replace('tick 3 true','echo 1411 >"$RUN/phocus.request"\ntick 3 true')
        steps=steps.replace('tick 12 true','echo 1412 >"$RUN/phocus.request"\ntick 12 true')
        steps=steps.replace('tick 29 true','echo 1413 >"$RUN/phocus.request"\ntick 29 true')
    with tempfile.TemporaryDirectory() as tmp:
        fake=Path(tmp)/'timeout'
        fake.write_text(provider);fake.chmod(0o700)
        result=subprocess.check_output(['sh','-c',header+part+steps,'x',tmp],text=True)
        return {int(k):v for k,*v in (s.split() for s in result.splitlines())}

if __name__=='__main__':
    before=replay(origin);after=replay(fixed)
    assert before[3]==['0','0','unknown'],before
    assert after[3][:3]==['1','1','none'] and after[4][:3]==['0','1','none'],after
    assert after[9][:3]==['0','0','unknown'] and after[9][3]==after[4][3]
    assert after[12][:3]==after[3][:3] and after[13][2]==after[19][2]=='connected'
    assert after[20][2]=='remount' and after[21][:3]==after[4][:3]
    assert after[27]==after[29] and after[29][1]=='0'
    live=replay(patch_supervisor(origin))
    assert live[3][-2:]==['1411','0'] and live[4][-2:]==['0','0']
    assert live[12][-2:]==['1412','0'] and live[13][2]=='connected'
    assert live[20][2]=='remount' and live[21][0]=='0'
    assert live[27]==live[29] and live[29][1]=='0'
    p=trial/'usb-prompt-14j.json'
    if p.is_file():
        witness=json.loads(p.read_text())
        v=witness['state']
        assert v['mode']=='photo' and v['session']=='down' and v['photo_ready'] and 'CODE = 40,' in witness['error']
        assert [int(v['usb_hold']),int(v['usb_packet_fresh']),v['usb_wait_reason']]==[0,0,before[3][2]]
    print('PASS 14j missing photo packet reproduced; attach, release, remount, settle and opt-out ok')
