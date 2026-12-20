"""Rehearse the exact packaged controller, with fake camera calls in a temporary tree."""
import json,sys,os,subprocess,tarfile,tempfile
from pathlib import Path
import package as b
if '--cold' in sys.argv:
    import cold
    cold.configure()
elif '--startup' in sys.argv:
    import startup
    startup.configure()
elif '--fast' in sys.argv:
    import fast
    fast.configure()


def part(s,key):
    i=s.index('\n'+key+'() {')+1
    f=s.index('\n',i)
    if s[f-1]=='}':return s[i:f]
    return s[i:s.index('\n}',f)+2]
def segment(s,a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]
def script(s):
    parallel='boot_pref_init() {' in s
    entry=part(stock_session,'s9_start_prefs')

    cold='boot_prepare() {' in s
    return r'''
set -uf
RUN=run;PROD=prod;LIVE=live;ROOT=.;HOME_DIR=video;PREF_LEDGER=video/vot-arbitrary-preference
mkdir video
s9_get(){ ep_reply="0 0 64 4 1 $drive"; }
drive_flags_valid(){ :; }
drive_number(){ :; }
pref_restore(){ [ ! -f "$PREF_LEDGER" ]; }
pref_store(){ :; }
bg() { log pref_begin; BG_PID=444; BG_PS=123; }
reap_bg() {
    [ "$NOW" -gt 4 ] || return 1
    BG_RC=0
    if [ "$CASE" = preffail ];then BG_RC=1; else rm -f "$PREF_LEDGER"; fi
}
mkdir run prod live
GUARD_ORIG=journal;PHOTO_BOOT_READY=1
S_SES=down;S_ST=;STL=;JOB=;JOB_KIND=;LAST=;SHUTDOWN=0;PENDING_EXIT=0;PENDING_STOP=0
USB_NATIVE_HOLD=0;USB_PACKET_FRESH=1;USB_LEND_HOLD=0;USB_EXPORT=0;USB_PTP=0;USB_PROCESSING=0
USB_WAIT_REASON=none;USB_HEARTBEAT=entry;USB_PROMPT=0;USB_READY_TICKET=0;USB_RESTORE_PHOTO=0
WAKE_WANT=0;WOKE=0;RESUME_BLOCK_REC=0;FAST_WAKE_PARK_AT=-1;FAST_WAKE_JOB=0;PROMPT_WAIT=0
ACTIVE_FPS=24;CODEC=prores_raw;PROFILE="raw_3920_2946_$FPS";TEMP_STATUS=moderate;TEMP_AT=3;DURATION=300
RESUME_POWER=active;RESUME_POWER_AT=3;FIRST_FRAME_LOGGED=0;GUI_OK=1;DETAIL=;SAVE_WAIT=0
ENTER_AT=0;ENTER_FAILS=0;DRIVE_RETRY=0;CMD_ID=hello;PUB=;PHOCUS_ID=0;usb_query=0;FIRST=1
NOW=3;MOUNTED=1;owner=yes;drive=6
log() { echo "$NOW $*" >> events; }
now() { :; }
report_line() { printf '%s\n' "$1"; }
usb_mounted_rw() { [ "$MOUNTED" = 1 ]; }
drive_read() { dg_value=$drive; }
drive_write() { log "write $1";drive=$1; }
boot_stock_owner() { [ "$owner" = yes ]; }
getprop() { echo running; }
fast_wake_converge() { return 1; }
wake() { :; }
gpu_mock() { :; }
wait() { return "$rc_test"; }
start_job() {
    JOB_KIND=$1;JOB=77;log "job $1 drive=$drive"
    if [ "$1" = enter ];then
        PHOTO_BOOT_READY=0
        s9_start_prefs || log s9_preferences_failed
    fi
}
''' + entry+'\n'+('\n'.join(part(s,k) for k in ['boot_pref_init','boot_pref_step'])+'\n' if parallel else '')+'\n'.join(part(s,k) for k in ['drive_restore','set_desired','converge','publish','job_done','sf'])+'\n'+(
    '\n'.join(part(s,k) for k in ['boot_wait','boot_drive_step','boot_finish','boot_prepare','boot_note','boot_abandon']) if cold else 'boot_prepare() { :; }')+'''
step() {
'''+('    boot_pref_step\n' if parallel else '')+(segment(s,'    if [ "$BOOT_PENDING" = 1 ] && [ "$DESIRED" != video ];','    if [ -f "$LIVE/drive-lost" ]') if cold else '')+segment(s,'    if [ '+('"$BOOT_REPAIR" = 0 ] && [ ' if cold else '')+'-f "$GUARD_ORIG" ] && [ "$DESIRED" = photo ]','    if [ "$io_measure" = 1 ]')+'''
    converge
    publish
    cat run/state.json
    NOW=$((NOW+1));RESUME_POWER_AT=$NOW
    if [ "$CASE" != stale ];then USB_HEARTBEAT=$NOW;fi
}
DESIRED=video;echo slow6:0 > journal
case "$CASE" in
    pref|preffail|prefcancel|prefnohealth|prefexport)
        echo true false 1 > "$PREF_LEDGER"
        case "$CASE" in
            prefexport) USB_EXPORT=1;USB_LEND_HOLD=1;USB_NATIVE_HOLD=1;;
            prefnohealth) RESUME_POWER=unknown;;
        esac;;
    normal) rm journal;drive=0;;
    foreign) drive=4;;
    disabled) owner=no;;
    invalid) echo broken > journal;;
    interrupted) DESIRED=photo;;
    unknown) USB_PACKET_FRESH=0;;
    busy) USB_PROCESSING=1;;
    export) USB_NATIVE_HOLD=1;USB_LEND_HOLD=1;USB_EXPORT=1;;
    unmounted) MOUNTED=0;;
    hot) TEMP_STATUS=high;;
    waiting) GUI_OK=0;;
    prompt) USB_PROMPT=1;USB_NATIVE_HOLD=1;;
esac
boot_prepare
step
if [ "$CASE" = cancel ] || [ "$CASE" = prefcancel ];then set_desired photo;fi
case "$CASE" in pref*) step;step;step;step;step;step;; esac
if [ "$CASE" = prompt ];then
    step;step; USB_NATIVE_HOLD=0;USB_PROMPT=0; step
fi
if [ "$CASE" = fail ];then
    step
    for x in 1 2;do
        rc_test=4;job_done;NOW=$((NOW+6));RESUME_POWER_AT=$NOW;step
    done
else
    step
    NOW=$((NOW+22));RESUME_POWER_AT=$NOW;step
fi
cat events >&2
'''
def replay(source,fps,scenario):
    text=script(source)
    with tempfile.TemporaryDirectory() as td:
        p=subprocess.run(['sh'],text=True,input=text,cwd=td,env=dict(PATH='/usr/bin:/bin',CASE=scenario,FPS=str(fps)),capture_output=True,timeout=3)
        assert not p.returncode,(scenario,p.stderr,p.stdout[-60:])
        rows=list(map(json.loads,p.stdout.splitlines()))
        return rows,p.stderr.strip().splitlines()
def run():
    global stock_session
    with tarfile.open(b.OUT/'release'/('x2v-'+b.V+'-package.tar')) as t:
        src=t.extractfile('payload'+b.D+'/supervisor.sh').read().decode()
        stock_session=t.extractfile('payload'+b.D+'/session.sh').read().decode()
    files=b.originals()
    old=files[b.M['supervisor']].decode()
    assert part(stock_session,'s9_start_prefs')==part(files[b.M['session']].decode(),'s9_start_prefs')

    oldrows,ev=replay(old,30,'previous')
    assert 's9_preferences_failed' in str(ev),ev
    logs={'Z':ev}
    cases='previous normal foreign interrupted disabled invalid unknown busy export unmounted hot waiting prompt stale cancel fail'.split()
    if 'boot_pref_init() {' in src:cases+='pref preffail prefcancel prefnohealth prefexport'.split()
    for fps in (24,25,30):
        for case in cases:
            rows,ev=replay(src,fps,case)
            got='\n'.join(ev)
            assert 's9_preferences_failed' not in got,(case,ev)
            if case in ('previous','normal','foreign','prompt','pref'):
                assert got.count('job enter')==1 and 'job exit' not in got,(case,ev)
                if case=='foreign':assert 'write' not in got and 'drive=4' in got
                if case=='previous':assert 'drive=0' in got and got.index('write 0')<got.index('job enter')
                if case=='prompt':assert all(v['boot_pending']==1 for v in rows[:3]) and '7 job enter' in ev[-2] and 's9_stock_snapshot' in ev[-1],ev
            elif case=='fail':
                assert got.count('job exit')==1 and rows[-1]['mode']=='photo',ev
            else:
                assert 'job enter' not in got and rows[-1]['mode']=='photo' and not rows[-1]['boot_pending'],(case,ev)
                if case in ('busy','export','unknown','disabled','invalid','waiting','unmounted'):assert 'write' not in got or case in ('unmounted','waiting')
            if case=='pref':assert got.index('boot_preference_restored')<got.index('write 0')<got.index('job enter')
            if case=='preffail':assert got.count('pref_begin')==2 and 'state=preference target=' in got,ev
            if case in ('prefnohealth','prefexport'):assert 'pref_begin' not in got
            logs[f'{fps}_{case}']=ev
    print('PASS',len(logs)-1,'boot cases; Z baseline:',logs['Z'],'new:',logs['30_previous'])
    (b.OUT/'controller-cases.json').write_text(json.dumps(logs,indent=2)+'\n')
if __name__=='__main__':run()
