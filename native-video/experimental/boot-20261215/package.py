"""Build only from the deployed Z control scripts. No modification to stock init."""
from pathlib import Path
import hashlib,json,sys,tarfile,subprocess,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'install-20261215q'))
import make as pkg
from make import hashes,one,sha,read

P=ROOT/'releases/x2v-20261215z-controls'
M=read(P/'manifest.json')
BASE=M['version']
V='20261215z1'
D='/blackbox/x2v-shutter-'+V
G='/blackbox/x2v-native-20261011/gui-startup-'+V
G0='/blackbox/x2v-native-20261011/gui-tracking-'+BASE
OUT=ROOT/'local-verification/boot-20261215'/V
def fresh(s):
    return s.replace(BASE,V).replace('gui-tracking-'+V,'gui-startup-'+V)
def originals():
    assert sha((P/M['package']).read_bytes())==M['sha256']=='b91c056fb9baac8be27420607e50a7e6cf7f1d62f885078a7807654d71684d22'
    with tarfile.open(P/M['package']) as t: files={k.name[7:]:t.extractfile(k).read() for k in t}
    assert {k:sha(v)for k,v in files.items()}==M['files']
    return files

def control(s):
    old=s.index('gate_end=')
    end=s.index('# X2D II 1.3.16.2.',old)
    s=s[:old]+(HERE/'gate.inc').read_text().replace('@GUI@',G)+s[end:]
    s=one(s,'# ---- main ----',(HERE/'restore.inc').read_text()+'\n# ---- main ----')
    s=one(s,'\ncatalog\nload; publish','''
load; boot_prepare; publish
# Startup should not have to wait for the first scan of the user's SSD.
now; CAT_RETRY_AT=$((NOW+3))''')
    s=one(s,'    if [ "$DESIRED" = photo ] && [ "$S_SES" = down ] &&','''    if [ "$DESIRED" = photo ] && [ "$S_SES" = down ] &&
       [ "$BOOT_REPAIR" = 0 ] && [ "$BOOT_FAILURE" = 0 ] &&''')
    s=one(s,'    [ "$S_SES" = up ] || [ "$WOKE" = 1 ] || [ "$JOB_KIND" = enter ] ||','''    [ "$BOOT_PENDING" = 1 ] || [ "$BOOT_REPAIR" = 1 ] || [ "$BOOT_FAILURE" = 1 ] ||
    [ "$S_SES" = up ] || [ "$WOKE" = 1 ] || [ "$JOB_KIND" = enter ] ||''')
    s=one(s,'    command_in\n','''    command_in
    if [ "$BOOT_PENDING" = 1 ] && [ "$DESIRED" != video ]; then boot_finish cancelled; fi
    if [ "$BOOT_REPAIR" = 1 ]; then boot_drive_step || :; fi
''')
    s=one(s,'    if [ -f "$GUARD_ORIG" ] && [ "$DESIRED" = photo ]', '''    if [ "$BOOT_REPAIR" = 0 ] && [ -f "$GUARD_ORIG" ] && [ "$DESIRED" = photo ]''')
    s=one(s,'    case "$DESIRED:$s" in','''    if [ "$BOOT_FAILURE" = 1 ]; then
        # An early refusal can leave no photo-ready marker, even when no
        # video graph was created. Use the stock recovery exactly once.
        [ "$USB_PACKET_FRESH:$USB_NATIVE_HOLD:$USB_PROCESSING" = 1:0:0 ] || return 0
        [ "$RESUME_POWER" = active ] || return 0
        BOOT_FAILURE=0
        log startup_restore_photo
        start_job exit
        return 0
    fi
    boot_wait && return 0
    case "$DESIRED:$s" in''')
    s=one(s,'            rm -f "$PROD/entering"\n','''            rm -f "$PROD/entering"
            # A retry after failure must re-check the actual graph and
            # recover a still-unconsumed journal before dispatch.
            if [ "$rc" != 0 ] && [ -f "$GUARD_ORIG" ] && [ ! -e "$LIVE/service.pid" ];then
                BOOT_REPAIR=1; BOOT_NEXT=0
            fi
''')
    s=one(s,'            fi;;\n        rec) if [ "$rc" = 0 ]; then','''            fi
            if [ "$rc" != 0 ] && [ "$DESIRED" = photo ] && [ "$PENDING_EXIT" = 0 ] &&
               [ "$PHOTO_BOOT_READY" = 0 ] && [ ! -f "$LIVE/photo-ready" ];then
                BOOT_FAILURE=1
                log "startup_needs_photo rc=$rc"
            fi
            if [ "$rc" = 0 ] || [ "$DESIRED" = photo ];then BOOT_ENTRY=0;fi;;
        rec) if [ "$rc" = 0 ]; then''')
    s=one(s,'    if [ "$PENDING_EXIT" = 1 ]; then PENDING_EXIT=0; start_job exit; return 0; fi',
        '    if [ "$PENDING_EXIT" = 1 ]; then PENDING_EXIT=0; BOOT_FAILURE=0; start_job exit; return 0; fi')
    s=one(s,'    if [ "$FAST_WAKE_PARK_AT" -ge 0 ] && [ "$DESIRED" = video ]; then phase=entering; fi','''    if [ "$FAST_WAKE_PARK_AT" -ge 0 ] && [ "$DESIRED" = video ]; then phase=entering; fi
    if [ "$BOOT_PENDING" = 1 ]; then phase=entering; ready=false; fi''')
    s=one(s,'p=\'{"schema":1,"backend_ready":','p=\'{"schema":1,"boot_pending":\'$BOOT_PENDING\',"backend_ready":')
    s=one(s,'    # A browser refresh must not contend', '''    [ "$BOOT_PENDING" = 0 ] && [ "$BOOT_FAILURE" = 0 ] && [ "$GUI_OK" = 1 ] || return 0
    # A browser refresh must not contend''')
    s=one(s,'CAT_VERIFY_AT=$((NOW + 3)); catalog; fi','CAT_VERIFY_AT=$((NOW + 3)); CAT_RETRY_AT=$((NOW+1)); fi')
    return s

def ui(s):
    s=one(s,'        property bool backendReady: false','''        property bool backendReady: false
        property bool bootPending: false''')
    s=one(s,'            detail = typeof v.detail','''            bootPending = v.boot_pending===1
            detail = typeof v.detail''')
    s=one(s,'if (!active && (v.job_kind==="enter"','if (!active && (v.boot_pending===1 || v.job_kind==="enter"')
    # The native chooser must remain clickable. Only the verified stock
    # pre-handoff state can use the existing opt-in USB ticket path.
    s=one(s,'!!(isUsbQuestion && ((rec && rec.busy) ||',
             '!!(isUsbQuestion && ((rec && rec.busy && !rec.bootPending) ||')
    s=one(s,'        var modeReady=(v.mode==="photo"', '''        var beforeHandoff=v.boot_pending===1 && v.mode==="video" && v.session==="down" &&
            v.phase==="entering" && v.photo_ready===true && v.source_pid===0 &&
            v.backend_ready===false && v.job_kind==="" && !root.pendingRecordAfterExposure &&
            modeTransition.targetMode==="video" && modeTransition.active
        var modeReady=beforeHandoff || (v.mode==="photo"''')
    s=one(s,'        var busy=rec.busy || ["idle","saved"].indexOf(v.phase)<0 || v.job_kind!=="" ||',
        '''        var busy=(!beforeHandoff && (rec.busy || ["idle","saved"].indexOf(v.phase)<0)) || v.job_kind!=="" ||''')
    s=one(s,'root.writeCmd("hello"); Qt.callLater(root.logKeymap);',
        'root.writeCmd("hello"); root.pollRec(); Qt.callLater(root.logKeymap);')
    return s

def payload():
    orig=originals()
    files={}
    loader=fresh(M['loader'])
    assert len(G)==len(G0)
    for path,data in orig.items():
        if path in (M['stub'],M['boot']):continue
        if path==M['loader']:
            data=one(data,G0.encode('utf-16le'),G.encode('utf-16le'))
        elif path in (M['session'],M['supervisor']):
            data=fresh(data.decode()).encode()
        elif path==G0+'/main.qml':
            data=ui(data.decode()).encode()
        files[fresh(path)]=data
    sup=fresh(M['supervisor'])
    files[sup]=one(control(files[sup].decode()),M['files'][M['loader']],sha(files[loader])).encode()
    for key in [M['watch'],*filter(lambda k:k.startswith('/system/') and k not in (M['boot'],M['stub'],M['loader']),orig)]:
        assert sha(files[fresh(key)])==M['files'][key]
    inherited={k:v for k,v in M['runtime'].items() if k not in M['files']}
    run={**inherited,**{k:sha(v) for k,v in files.items()}}
    boot,stub=map(fresh,(M['boot'],M['stub']))
    files[boot]=(HERE/'boot.sh').read_text().replace('@FALLBACK@',M['boot']).replace('@ROOT@',D).replace('@STUB@',stub).encode()
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(run)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+M['boot']+'\nfi\nexec /system/bin/sh '+sup+'\n').encode()
    return files,dict(M,version=V,requires=BASE,fallback=BASE,parent_sha=M['sha256'],
        trial_sha=None,loader=loader,boot=boot,stub=stub,session=fresh(M['session']),supervisor=sup,
        watch=fresh(M['watch']),files={k:sha(v) for k,v in files.items()},runtime=run)

def adapt(s):
    return fresh(s).replace('20261215s',BASE).replace('15s_selected','15z_selected').replace('Requires 15s','Requires 15z').replace('reload 15s','reload 15z')
def helper(name):
    raw=(P/name).read_bytes()
    assert sha(raw)+'  '+name in (P/'tools.sha').read_text().splitlines()
    return adapt(raw.decode())
def installers(m):
    a=helper('activate.sh')
    a=one(a,'    files="$STUB $BOOT"', '''    [ ! -e "$D/boot-used" ] && [ ! -e "$D/boot-approved" ] || fail previous_trial
    echo "$D" > "$D/boot-once" || fail arm_trial
    files="$STUB $BOOT"''')
    return {'activate.sh':a,'qa_release.sh':helper('qa_release.sh'),'launch.sh':helper('launch.sh'),
        'preflight.sh':helper('preflight.sh'),'runtime.sha':hashes(m['runtime']),'payload.sha':hashes(m['files'],'payload')}
def main():
    pkg.payload=payload;pkg.installers=installers
    pkg.OUT=OUT/'release';pkg.B=OUT;pkg.V=V;pkg.G=G
    with tempfile.TemporaryDirectory() as d:
        pkg.HERE=Path(d)
        for name in ('revert.sh','rates.sh'):
            (pkg.HERE/name).write_text(helper(name))
        pkg.build()
if __name__=='__main__':main()
