"""Build an isolated AF trial for the installed 13b. No device access."""
from pathlib import Path
import hashlib, io, json, subprocess, sys, tarfile
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'native-video/product/shutter'))
from menu_candidate import one, read_baseline, align_boot
from ui import assets, G
OLD = '20261213a'
BASE = '20261213b'
CAND = '20261214b'
PREFIX = '/blackbox/x2v-shutter-'
D = PREFIX+CAND
OUT = ROOT/'local-verification/af-drive-20261214'/CAND
GUARD = (HERE/'guard.sh').read_text()
PREVIOUS = (ROOT/'native-video/product/shutter/drive.sh').read_text()

def digest(x): return hashlib.sha256(x).hexdigest()

def session(src):
    s = one(src, PREVIOUS, GUARD)
    s = one(s, PREFIX+OLD+'/af-watch.sh', D+'/af-watch.sh')
    # Never stop the photo service if we already know the policy won't work.
    before = '    field focus_mode > "$HOME_DIR/photo-focus-mode"'
    s = one(s, before, '''    if [ -e "$GUARD_ORIG" ] || ! drive_preflight; then
        log drive_preflight_failed; echo down > "$LIVE/session"; return 4
    fi
'''+before)
    s = one(s, '    [ "$ok" = 1 ] && drive_guard || ok=0',
                '    [ "$ok" = 1 ] && drive_prepare || ok=0')
    s = one(s, '    case "\x24{1:-prores_raw}" in', '''    if [ -e "$LIVE/drive-lost" ] || ! drive_guard ||
       [ "$(field forward_input_events)" != 'E_CameraKeyOption_Override(3)' ]; then
        log rec_refused_unprotected_keys
        return 3
    fi
    case "\x24{1:-prores_raw}" in''')
    return s

def supervisor(src):
    s = one(align_boot(src), PREVIOUS, GUARD)
    s = one(s, PREFIX+OLD+'/session.sh', D+'/session.sh')
    # Existing power poll only. Keep the normal temperature command separate.
    s = one(s, 'system -p system_state > "$1"', 'system -p system_state,debug_options > "$1"')
    s = one(s, "                *'E_SystemState_Suspend(3)'*", '''                'debug_options = '*)
                    if [ "$S_SES" = up ] && [ "$DESIRED" = video ] &&
                       [ "$SHUTDOWN" = 0 ] && ! drive_flags_valid "$l"; then
                        log drive_policy_changed
                        set_desired photo
                    fi;;
                *'E_SystemState_Suspend(3)'*''')
    return s

def watcher(src):
    # Ordinary viewfinder uses the AF loop's one snapshot, including MF.
    # Navigation/VOT keep their own ownership; only observe the route there.
    s = one(src,'log "WATCH_START owner=$owner"',GUARD[GUARD.index('drive_number()'):GUARD.index('drive_policy()')] +
            (HERE/'watch.inc').read_text()+'log "WATCH_START owner=$owner"')
    s = one(s, '    case "$context" in', '''    if [ "$context" != viewfinder ]; then
        now
        if [ "$NOW" -ge "$wr_other_at" ]; then
            wr_other_at=$((NOW+1))
            wr_view=$(timeout 1 odindb-send -s camera -p drive_mode,forward_input_events 2>/dev/null) || wr_view=
            same_owner && session_up && [ ! -e "$LIVE/video-afc.stop" ] || break
            watch_route "$wr_view" || { [ "$?" -eq 2 ] || break; }
            read_file "$PROD/af-context"; [ "$FILE_TEXT" = "$context" ] || continue
        fi
    fi
    case "$context" in''')
    s = one(s, 'focus_mode,af_status,', 'focus_mode,enabled_focus_modes,af_status,')
    i=s.index('    case "$values" in')
    j=s.index('    if [ -z "$mode" ]',i)
    s=s[:i]+'''    same_owner && session_up && [ ! -e "$LIVE/video-afc.stop" ] || break
    watch_route "$values" || { [ "$?" -eq 2 ] || break; sleep .3; continue; }
'''+s[j:]
    s = one(s, '            if af_native_active && same_owner && session_up; then', '''            now
            if afc_available && [ "$NOW" -ge "$afc_retry_at" ] &&
               af_native_active && same_owner && session_up; then
                afc_retry_at=$((NOW+2))''')
    return s

def build():
    ref=json.loads((ROOT/'BASELINE.json').read_text())
    rel=ROOT/ref['release']
    m=json.loads((rel/'manifest.json').read_text())
    assert m['version']==ref['version']==BASE
    view,sup=read_baseline()
    s=(ROOT/'releases/x2v-20261213a-shutter/session.sh').read_bytes()
    w=(ROOT/'releases/x2v-20261213a-shutter/af-watch.sh').read_bytes()
    runtime=m['runtime'].copy()
    for fn,data in [('session.sh',s),('af-watch.sh',w)]:
        assert runtime.pop(PREFIX+OLD+'/'+fn)==digest(data)
    assert runtime.pop(PREFIX+BASE+'/supervisor.sh')==digest(sup.encode())
    sup,gui=assets(rel,ref,m,view,supervisor(sup),BASE,CAND,D)
    runtime={k:v for k,v in runtime.items() if not k.startswith(G+BASE+'/') and k!=m['loader']}
    runtime.update({k:digest(v) for k,v in gui.items()})
    target={'supervisor.sh':sup,'session.sh':session(s.decode()),'af-watch.sh':watcher(w.decode())}
    runtime.update({D+'/'+fn:digest(v.encode()) for fn,v in target.items()})
    lines=''.join(v+'  '+k+'\n' for k,v in sorted(runtime.items()))
    target['launch.sh']=f"""#!/system/bin/sh
set -eu
sha256sum -c - >/dev/null <<'X2V_FILES'
{lines}X2V_FILES
exec /system/bin/sh {D}/supervisor.sh
"""
    qa=(rel/'qa_release.sh').read_text().replace(BASE,CAND).replace(OLD,BASE)
    qa=one(qa,next(q for q in qa.splitlines() if q.startswith('STUB=')), 'STUB='+D+'/launch.sh')
    qa=one(qa,'log "changing runtime $1"', '''[ ! -e /blackbox/x2v-native-20261011/video/drive-before-video ] || exit 8
if [ "$1" = test ]; then
    sha256sum -c trial.sha >/dev/null
    sha256sum -c runtime.sha >/dev/null
    awk '$2=="/blackbox" && $4 !~ /(^|,)noexec(,|$)/ {ok=1} END{exit !ok}' /proc/mounts
    sh ./preflight.sh stock
fi
log "changing runtime $1"''')
    qa=one(qa,'log "runtime $1 ready $lp"',f'''gui=$(pidof camera-gui)
case "$gui" in ''|*[!0-9]*) exit 9;; esac
if [ "$1" = test ]; then
    grep -Fq "$D/libx2v_gui_motion_{CAND}.so" "/proc/$gui/maps" || exit 10
else
    grep -Fq "{m['loader']}" "/proc/$gui/maps" || exit 10
fi
log "runtime $1 ready $lp"''')
    target['qa_release.sh']=qa
    target['preflight.sh']='#!/system/bin/sh\nset -eu\n'+GUARD+'\n'+(HERE/'preflight.inc').read_text()
    target['runtime.sha']=lines
    target['trial.sha']=''.join(digest(v.encode())+'  '+k+'\n' for k,v in sorted(target.items()))
    OUT.mkdir(parents=True,exist_ok=True)
    p=OUT/'af-trial.tar'
    with tarfile.open(p,'w',format=tarfile.USTAR_FORMAT) as t:
        for path,b in sorted(gui.items()):
            assert path.startswith((D+'/', G+CAND+'/')) and '..' not in path
            a=tarfile.TarInfo(path.removeprefix('/blackbox/'))
            a.size=len(b)
            a.mode=0o755 if path.endswith('.so') else 0o644
            t.addfile(a,io.BytesIO(b))
            q=OUT/'ui'/path.removeprefix(G+CAND+'/')
            if path.startswith(G):
                q.parent.mkdir(parents=True,exist_ok=True)
                q.write_bytes(b)
        for fn,v in target.items():
            if fn.endswith('.sh'):subprocess.run(['sh','-n'],input=v.encode(),check=True)
            a=tarfile.TarInfo(D.removeprefix('/blackbox/')+'/'+fn)
            a.mode=0o755 if fn.endswith('.sh') else 0o644
            a.size=len(v.encode())
            t.addfile(a,io.BytesIO(v.encode()))
            (OUT/fn).write_text(v)
    meta=dict(base=BASE,trial=CAND,persistent=False,folder=D,sha256=digest(p.read_bytes()),runtime=runtime)
    (OUT/'trial.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(p.relative_to(ROOT),p.stat().st_size,meta['sha256'][:12])
if __name__=='__main__': build()
