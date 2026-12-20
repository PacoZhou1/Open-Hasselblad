"""Extract and execute pure controller blocks from the pinned A9 release, offline."""
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

from preference_ack import daemon
from replay import block

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
BASE=ROOT/'local-verification/recovery-20261216'
OUT=BASE/'audit-af'
REL=BASE/'20261216a9/release'
MKSH=ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
PIN='40e026ff88b23dd7445746e64720952a8f07ea9bf27bf76ec1e75a1d581047bd'


def release():
    meta=json.loads((REL/'manifest.json').read_text())
    archive=REL/meta['package']
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==meta['sha256']==PIN
    with tarfile.open(archive) as tar:
        binary={i.name[7:]:tar.extractfile(i).read() for i in tar if i.isfile()}
    assert {k:hashlib.sha256(v).hexdigest() for k,v in binary.items()}==meta['files']
    return {Path(k).name:v for k,v in binary.items()}


def shell(code):
    # No camera binaries or scripts. Only local, explicitly selected functions.
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        p=subprocess.run([MKSH,'-s'],input=code,check=True,capture_output=True,
                         cwd=folder,text=True,timeout=4,env={'PATH':'/bin:/usr/bin'})
        return p.stdout.strip().splitlines()


def ack_trials(source):
    init=next(l for l in source.splitlines() if l.startswith('owner=$1;last='))
    start=source.index('    if [ -z "$extra" ] && [ "$seq" != "$last" ]')
    commit=source[start:source.index('\ndone',start)]
    assert 'odindb' not in commit and 'kill ' not in commit
    # Run only the commit and publication fragment in deterministic ticks.
    # Drop the first rename, not the commit, and model a replacement request.
    code=r'''
set -u
set -- 9
LIVE=$PWD
pref_commit_request() {
    commits=$((commits+1))
    [ "$scenario" != commit_once ] || [ "$commits" -gt 1 ]
}
mv() {
    attempts=$((attempts+1))
    case "$scenario:$attempts" in lost_once:1|replace:1|permanent:*) return 1;; esac
    command mv "$1" "$2"
}
idle_wait() { :; }
sleep() { :; }
for scenario in normal lost_once permanent replace commit_once; do
    rm -f "$LIVE/vot-pref-ack" "$LIVE/vot-pref-ack.tmp"
    commits=0 attempts=0 extra= action=arm value=true seq=42
''' + init + r'''
    n=0
    while [ "$n" -lt 45 ];do
        n=$((n+1))
        if [ "$scenario" = replace ] && [ "$n" = 2 ];then seq=43; action=intent; value=false;fi
''' + commit + r'''
    done
    ack=none
    if [ -r "$LIVE/vot-pref-ack" ];then read -r ack < "$LIVE/vot-pref-ack";fi
    print "$scenario $commits $attempts $ack"
done
'''
    return {name:dict(commits=int(c),publications=int(p),ack=ack)
            for name,c,p,ack in (l.split() for l in shell(code))}


def receipt_result(binary):
    src=next(v.decode() for k,v in binary.items() if k.startswith('x2v_vot_preference_daemon_'))
    prior,after=ack_trials(src),ack_trials(daemon(src))
    assert prior['lost_once']==dict(commits=1,publications=1,ack='none')
    assert after['lost_once']==dict(commits=1,publications=2,ack='42')
    assert after['permanent']==dict(commits=1,publications=45,ack='none')
    for x in (prior,after):
        assert x['normal']==dict(commits=1,publications=1,ack='42')
        assert x['replace']==dict(commits=2,publications=2,ack='43')
        assert x['commit_once']==dict(commits=2,publications=1,ack='42')
    return dict(package=prior,candidate=after)


def profiles(binary):
    sup=binary['supervisor.sh'].decode()
    sess=binary['session.sh'].decode()
    decode=sup[sup.index('profile_decode() {'):sup.index('set_codec() {')]
    route=sess[sess.index('ADAPTER=mode21-c-24fps;'):sess.index('\nVIEW=isp\nPRELOAD=')]
    assert not any(k in decode+route for k in ('odindb','kill ','setprop ','/proc/'))
    code='''set -eu
log(){ :; }
PROD=$PWD
CODEC=prores_raw
FPS=24
ETC=.
echo raw_3920_2946_30 > profile
''' + decode + '''
for r in 50 24 50 25 50 30;do
    choose_profile raw_3920_2946_$r
    read saved < profile
''' + route + '''
    print "$FPS $PROFILE $saved $ADAPTER $GRAPH $RESIDENT $LIB $LIB_SHA $X2V_OEM_DPC_PROFILE $TRIAL_VOT"
done
if profile_decode raw_3920_2946_50;then exit 7;fi
'''
    results=[]
    saved='30'
    for line in shell(code):
        rate,chosen,durable,adapter,graph,token,lib,sha,dpc,vot=line.split()
        if rate!='50':
            saved=rate
        assert chosen=='raw_3920_2946_'+rate and durable=='raw_3920_2946_'+saved
        receiver=binary[Path(lib).name]
        assert hashlib.sha256(receiver).hexdigest()==sha
        assert all(x.encode() in receiver for x in [adapter,graph,token,dpc]) and vot=='1'
        results.append(dict(rate=int(rate),persisted=int(saved),token=token))
    assert [r['rate'] for r in results]==[50,24,50,25,50,30]
    return results


def js_checks(binary,paths):
    qml={k:v.decode() for k,v in binary.items() if k.endswith(('.js','.qml'))}
    main=qml['main.qml']
    def functions(name,items):
        source=qml[name+'.qml']
        return '\n'.join(block(source,'    function '+f+'(') for f in items.split())
    def expr(src,start,end):
        return src.split(start,1)[1].split(end,1)[0].strip()
    profile=qml['RecordingProfiles.qml']
    keys=qml['BodyKeys.qml']
    fragments=dict(
        main=functions('main','videoMenuHalf consumeVideoHalfPress releaseMenuHalf skipMenuCounter '
                      'handleVideoFullPress shutterTrigger pollShutter queueShutterEdges '
                      'drainShutterEdges cancelShutterSequence desiredAfContext requestRecordingStart'),
        body=functions('BodyKeys','isFullPressKey isFnEvent isHalfPressEvent semanticShutterInput '
                       'recordToggle startRecording'),
        profile=functions('RecordingProfiles','find fpsList select selectFps'),
        rows=expr(profile,'readonly property var profiles:','property string selectedProfileId:'),
        canRecord=expr(profile,'readonly property bool canRecord:', '\n'),
        canStart=expr(keys,'readonly property bool canStart:', 'focus: false'),
        rawRate=expr(main,'readonly property int rawRate:', 'readonly property double durationTicks:'),
        shared=expr(main,'item.touchTracking.sharedMl=Qt.binding(function() {','});'),
        tracking=qml['TouchTrackingController.js'],clock=qml['FirstReceipt.js'],
        counter=qml['ShutterCounter.js'].removeprefix('.pragma library'),
        pref=functions('VideoTouchTracking','queuePreference pumpPreference'),
        paths=paths)
    js='const src='+json.dumps(fragments)+';\n'+(HERE/'audit_a9.js').read_text()
    result=subprocess.run(['node'],input=js,text=True,capture_output=True,timeout=5)
    if result.returncode:
        raise ValueError(result.stderr[-1400:])
    return json.loads(result.stdout)


if __name__=='__main__':
    files=release()
    paths=profiles(files)
    print(json.dumps(dict(sha256=PIN,verified_files=len(files),routes=paths,
                          acknowledgements=receipt_result(files),ui=js_checks(files,paths)),
                     indent=2))
