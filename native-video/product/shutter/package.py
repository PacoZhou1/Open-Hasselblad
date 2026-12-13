"""20261213a: bind only to the installed, verified 12b package. No binary edits."""
from pathlib import Path
import hashlib, subprocess, tarfile, json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BASE=ROOT/'releases/x2v-20261212b-quality'
OUT=ROOT/'releases/x2v-20261213a-shutter'
OLD='/blackbox/x2v-input-release-20261212b'
D='/blackbox/x2v-shutter-20261213a'
PKG=BASE/'x2v-20261212b-package.tar'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def one(src,a,b):
    if src.count(a)!=1: raise ValueError(a)
    return src.replace(a,b)
def build():
    assert sha(PKG)=='c359894b526b26ce4b1a6938f4ceea61c248214daa2ab48252918ced793c011e'
    OUT.mkdir(exist_ok=True)
    with tarfile.open(PKG) as t:
        a={Path(m.name).name:t.extractfile(m).read().decode() for m in t if m.isfile() and m.name.endswith('.sh')}
    guard=(HERE/'drive.sh').read_text()
    # Restore only on stock. No drive changes during graph teardown or power off.
    s=a['session.sh'].replace(OLD,D)
    s=one(s,'arm_video_keys() {',guard+"""
arm_video_keys() {
    drive_guard || return 1""")
    s=one(s,'    [ "$ok" = 1 ] && live_on || ok=0','''    [ "$ok" = 1 ] && drive_guard || ok=0
    [ "$ok" = 1 ] && live_on || ok=0''')
    s=one(s,'        if wait_normal 40 && wait_idle 20; then','''        if wait_normal 40 && wait_idle 20; then
            drive_restore || log drive_restore_pending''')
    a['session.sh']=s
    u=a['supervisor.sh'].replace(OLD,D)
    u=one(u,'log "boot_ready"',guard+"""
log "boot_ready"
# A loss of power can bypass restore_stock. Never write while USB owns storage.
DRIVE_RETRY=0""")
    u=one(u,'    command_in\n    converge','''    command_in
    if [ -f "$GUARD_ORIG" ] && [ "$DESIRED" = photo ] && [ "$S_SES" = down ] &&
       [ -z "$JOB" ] && [ "$SHUTDOWN" = 0 ] && [ "$USB_NATIVE_HOLD" = 0 ] &&
       [ "$USB_PACKET_FRESH" = 1 ] && [ "$PENDING_EXIT" = 0 ]; then
        now
        if [ "$NOW" -ge "$DRIVE_RETRY" ] && [ "$(getprop init.svc.camera-service)" = running ]; then
            DRIVE_RETRY=$((NOW+5))
            drive_restore || log drive_restore_pending
        fi
    fi
    converge''')
    # Reuse the existing AF query, no polling thread. A drive grid change
    # belongs to the user: never overwrite it while the native UI is closing.
    w=a['af-watch.sh']
    w=one(w,'focus_mode,af_status,exposure_status,find_focus_active ','focus_mode,af_status,exposure_status,find_focus_active,drive_mode,forward_input_events ')
    w=one(w,'    parse_status "$values"','''    parse_status "$values"
    case "$values" in
        *"drive_mode = E_DriveModes_SelfTimer(2)"*"forward_input_events = E_CameraKeyOption_Override(3)"*|*"forward_input_events = E_CameraKeyOption_Override(3)"*"drive_mode = E_DriveModes_SelfTimer(2)"*) ;;
        *"drive_mode = E_DriveModes_"*)
            if same_owner && session_up && [ ! -e "$LIVE/video-afc.stop" ]; then
                echo "$owner" > "$LIVE/drive-lost"
                log DRIVE_GUARD_LOST
                break
            fi;;
    esac''')
    a['af-watch.sh']=w
    a['session.sh']=one(s,'    echo up > "$LIVE/session"','    rm -f "$LIVE/drive-lost"\n    echo up > "$LIVE/session"')
    u=one(u,'    command_in\n','''    command_in
    if [ -f "$LIVE/drive-lost" ] && [ "$S_SES" = up ] && [ -z "$JOB" ] &&
       [ "$SHUTDOWN" = 0 ] && [ "$DESIRED" = video ]; then
        dg_owner=; dg_active=
        read dg_owner < "$LIVE/drive-lost" && read dg_active < "$LIVE/service.pid" &&
            [ -n "$dg_owner" ] && [ "$dg_owner" = "$dg_active" ] &&
            { log drive_guard_lost; set_desired photo; }
        rm -f "$LIVE/drive-lost"
    fi
''')
    a['supervisor.sh']=u
    stub=a.pop('x2v_video_supervisor_20261212b.sh')
    boot=a.pop('x2v_product_boot_20261212b.sh')
    assert set(a)=={'session.sh','supervisor.sh','af-watch.sh'}
    for name,script in a.items():
        p=OUT/name; p.write_text(script)
        old=OLD+'/'+name
        line=next(l for l in stub.splitlines() if l.endswith('  '+old))
        stub=one(stub,line,sha(p)+'  '+D+'/'+name)
    stub=stub.replace(OLD,D).replace('x2v_video_supervisor_20261212a','x2v_video_supervisor_20261212b')
    (OUT/'x2v_video_supervisor_20261213a.sh').write_text(stub)
    (OUT/'x2v_product_boot_20261213a.sh').write_text(boot.replace('20261212b','20261213a'))
    q=(BASE/'qa_release.sh').read_text().replace('/blackbox/x2v-permanent-20261212b',D).replace(OLD,D)
    q=q.replace('/blackbox/x2v-input-release-20261212a',OLD).replace('x2v_prr_play_20261110a','x2v_prr_play_20261212b')
    q=q.replace('/system/etc/x2v/x2v_video_supervisor_20261212b.sh',D+'/x2v_video_supervisor_20261213a.sh')
    q=q.replace('x2v_product_boot_20261212a','x2v_product_boot_20261212b')
    (OUT/'qa_release.sh').write_text(q)
    for f in OUT.glob('*.sh'):subprocess.run(['sh','-n',f],check=True)
    (OUT/'payload.sha').write_text(''.join(sha(f)+'  '+f.name+'\n' for f in sorted(OUT.glob('*.sh'))))
if __name__=='__main__':build()
