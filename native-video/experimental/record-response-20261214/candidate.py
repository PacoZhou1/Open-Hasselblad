"""Build an offline, reversible trial from the exact installed 14h. No camera I/O."""
import hashlib, json, sys, tarfile, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'native-video/product/shutter'))
from menu_candidate import one
OLD='20261214h'
NEW='20261214i'
RELEASE=ROOT/'releases/x2v-20261214h-controls'
OUT=ROOT/'local-verification/record-response-20261214'/NEW
GUI='/blackbox/x2v-native-20261011/gui-tracking-'
D='/blackbox/x2v-shutter-'
def sha(b):return hashlib.sha256(b).hexdigest()

def hint_only(t):
    live=t['X2VLiveViewImage.qml']
    t['X2VLiveViewImage.qml']=one(live,'            if (acceptVideoDouble(pt)) return;',
            (HERE/'double.inc').read_text()+'            if (acceptVideoDouble(pt)) return;')
    t['VideoTouchTracking.qml']=one(t['VideoTouchTracking.qml'],'    readonly property bool canPreview:',
        '''    readonly property bool identificationBlocksDouble: viewModel !== null &&
        trialEnabled && !viewModel.isAfDisabledByFocusRingInMf && Camera.focus_mode===4 && Camera.focus_area===2 &&
        (Camera.object_detection===1 || Camera.object_detection===2)
    readonly property bool canPreview:''')
    ui=one(t['main.qml'],'                root.uiLog("vot_"+action,detail);',
        '''                if (action==="tracking_hint") trackingHint.restart();
                root.uiLog("vot_"+action,detail);''')
    ui=one(ui,'    Text {\n        id: noticeText', (HERE/'hint.inc').read_text()+'    Text {\n        id: noticeText')
    t['main.qml']=ui
    return t

def patches(t):
    ui=hint_only(t)['main.qml']
    ui=one(ui,'Math.max(1, rec.frames)','Math.max(0, rec.frames)')
    # For a constant-rate RAW movie the last fully written frame, not
    # a process clock or UI animation, determines the visible playhead.
    ui=one(ui,'        property int durationTicks: rec.phase === "recording" ? Math.round(shownSeconds * 90000) : 0',
        '''        readonly property int rawRate: rec.profileId === "raw_3920_2946_24" ? 24 :
            rec.profileId === "raw_3920_2946_25" ? 25 : rec.profileId === "raw_3920_2946_30" ? 30 : 0
        readonly property double durationTicks: rec.phase !== "recording" ? 0 : rawRate > 0 ?
            Math.max(0, frames - 1) * (90000 / rawRate) : Math.round(shownSeconds * 90000)
        onPhaseChanged: { shownSeconds = 0; anchorAt = 0; }''')
    ui=one(ui,'            if (rec.phase !== "recording") { shownSeconds = 0;',
        '            if (rawRate || rec.phase !== "recording") { shownSeconds = 0;')
    ui=one(ui,'running: rec.phase === "recording" || recorder.shownSeconds > 0;',
        'running: (!recorder.rawRate && rec.phase === "recording") || recorder.shownSeconds > 0;')
    ui=one(ui,'        id: recorder\n','''        id: recorder
        readonly property bool waitingForStart: bodyKeys.startCommandPending || root.pendingRecordAfterExposure !== null
''')
    ui=one(ui,'Timer { interval: 250; repeat: true; running: true; onTriggered: root.pollRec() }',
        '''Timer { interval: recorder.waitingForStart || rec.phase==="starting" ? 75 : 250
            repeat: true; running: true; onTriggered: root.pollRec() }''')
    ui=one(ui,'            if (typeof v.phase === "string") phase = v.phase;', '''            var incomingPhase = typeof v.phase === "string" ? v.phase : phase;
            if (incomingPhase !== phase && (incomingPhase === "starting" || incomingPhase === "recording"))
                root.uiLog("rec_response",{at:Date.now(),phase:incomingPhase,frames:v.frames,seconds:v.seconds,id:v.command_id});''')
    ui=one(ui,'            if (typeof v.duration_limit_seconds', '''            // A phase observer must see this clip's count, not the previous one.
            phase = incomingPhase;
            if (typeof v.duration_limit_seconds''')
    t['main.qml']=ui
    badge=one(t['RecordingOverlay.qml'],'    readonly property bool busy: recorder.phase === "starting" || recorder.phase === "finalizing"',
        '''    readonly property bool preparing: recorder.phase === "starting" ||
        (recorder.phase === "recording" && recorder.frames === 0) ||
        (recorder.waitingForStart === true && ["idle","saved","error"].indexOf(recorder.phase)>=0)
    readonly property bool busy: preparing || recorder.phase === "finalizing"''')
    t['RecordingOverlay.qml']=one(badge,'recorder.phase === "starting" ? "正在启动…"','root.preparing ? "正在启动…"')
    return t

def session(src):
    s=one(src,'rec() {\n',(HERE/'record.inc').read_text()+'rec() {\n')
    s=one(s,'''    c=$(status_field clip)
    send stop 40 || return 5''','''    if rx_field codec && [ "$VALUE" = prores_raw ] && rx_field clip && [ -n "$VALUE" ]; then
        c=$VALUE
        post_stop || return 5
    else
        c=$(status_field clip)
        send stop 40 || return 5
    fi''')
    i=s.index('    if [ -e "$LIVE/drive-lost" ] || ! drive_guard')
    j=s.index('        log rec_refused',i)
    s=s[:i]+'''    log record_guard_begin
    if [ -e "$LIVE/drive-lost" ] || ! rec_route; then
'''+s[j:]
    i=s.index('    send "rec $d')
    j=s.index('    echo "$d"',i)
    return s[:i]+'''    codec=\x24{1:-prores_raw}
    if [ "$codec" = prores_raw ]; then
        send_record || return 5
    else
'''+''.join('    '+line for line in s[i:j].splitlines(keepends=True))+'''    fi
'''+s[j:]

def supervisor(src):
    s=one(src,'PUB=""\npublish() {','''PUB=""
START_SOURCE=0; START_SEQ=; FIRST_FRAME_LOGGED=1
publish() {''')
    s=one(s,'    JOB_KIND=$1\n    if [ "$1" = enter ]','''    JOB_KIND=$1
    if [ "$1" = rec ]; then
        sf seq_ack; START_SEQ=$SF
        START_SOURCE=0
        read -r START_SOURCE < "$LIVE/service.pid" || START_SOURCE=0
        FIRST_FRAME_LOGGED=0
    fi
    if [ "$1" = enter ]''')
    s=one(s,'    usb_held=false;', (HERE/'route.inc').read_text()+'    usb_held=false;')
    job_log=next(line for line in s.splitlines() if 'log "job_end $JOB_KIND' in line)
    s=one(s,job_log,'''    if [ "$JOB_KIND" = rec ]; then
        # Avoid a three-process pipeline in the critical first seconds.
        log "job_end $JOB_KIND rc=$rc"
    else
    '''+job_log+'''
    fi''')
    # Keep all command, power, storage and thermal checks in their existing order.
    return one(s,'    sleep 0.2\ndone\nlog "disabled"', '''    if [ "$phase" = starting ];then sleep 0.06;else sleep 0.2;fi
done
log "disabled"''')

def read():
    m=json.loads((RELEASE/'manifest.json').read_text())
    archive=RELEASE/m['package']
    if m['version']!=OLD or sha(archive.read_bytes())!='007e84a1cd9b0c9a3d33f2387d9664efc43e286f2a9097962b9e51d07f0b9840':
        raise ValueError('wrong parent')
    with tarfile.open(archive) as a:
        files={k:a.extractfile('payload'+k).read() for k in m['files']}
    if {k:sha(b) for k,b in files.items()}!=m['files']:raise ValueError('changed payload')
    return m,files

def build():
    m,files=read()
    ui={Path(k).name:b.decode() for k,b in files.items() if k.startswith(GUI+OLD+'/') and k.endswith(('.qml','.js'))}
    changed=patches(ui.copy())
    assert {k for k in ui if ui[k]!=changed[k]}=={'main.qml','RecordingOverlay.qml','VideoTouchTracking.qml','X2VLiveViewImage.qml'}
    patch={GUI+NEW+'/'+k:changed[k].encode() for k in ui}
    for k,b in files.items():
        if k.startswith(GUI+OLD+'/'):
            patch.setdefault(k.replace(OLD,NEW),b)
    loader=m['loader']
    lib=one(files[loader],('gui-tracking-'+OLD).encode('utf-16-le'),('gui-tracking-'+NEW).encode('utf-16-le'))
    patch[loader.replace(OLD,NEW)]=lib
    sup=supervisor(files[m['supervisor']].decode())
    sup=one(sup,m['runtime'][loader],sha(lib))
    for name,src in (('session',session(files[m['session']].decode())),('watch',files[m['watch']].decode()),('supervisor',sup)):
        patch[m[name].replace(OLD,NEW)]=src.replace(OLD,NEW).encode()
    assert not any(k.startswith('/system/etc/') for k in patch)
    return m,patch

def main():
    m,files=build()
    ui=OUT/'ui';ui.mkdir(parents=True,exist_ok=True)
    if (OUT/'device-staged').exists():raise RuntimeError('sealed build')
    for k,b in files.items():
        path=(ui if k.startswith(GUI) else OUT)/Path(k).name
        path.write_bytes(b)
        if k.endswith('.sh'):subprocess.run(['sh','-n',path],check=True)
        if k.endswith('.qml') and path.name in ('main.qml','VideoTouchTracking.qml','X2VLiveViewImage.qml','RecordingOverlay.qml'):
            subprocess.run([Path(sys.executable).with_name('pyside6-qmlformat'),path],check=True,stdout=subprocess.DEVNULL)
    subprocess.run(['node',ROOT/'native-video/product/verify_keys.js',ui],check=True)
    runtime={k:v for k,v in m['runtime'].items() if k not in m['files']}
    assert len(runtime)==4
    runtime.update({k:sha(b) for k,b in files.items()})
    doc=dict(parent=OLD,version=NEW,runtime=runtime,stage='desktop',installed=False)
    (OUT/'trial.json').write_text(json.dumps(doc,indent=2)+'\n')
    print('Offline candidate',NEW,len(files),'files. No boot selector.')
if __name__=='__main__':main()
