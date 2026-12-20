"""Offline AF/keys release. Retain the 13b player and capture pipeline by default."""
from pathlib import Path
import io,sys,tarfile,json,subprocess,hashlib
import build as af
from build import ROOT,HERE,BASE,one,digest
sys.path.insert(0,str(HERE.parent/'quality-20261214'))
import package_camera as quality
import rate_qa
A=quality.V
V='20261214h'
CONTROLS_ONLY=True
PLAYER='x2v_prr_play_20261212b' if CONTROLS_ONLY else 'x2v_prr_play_'+A
D=af.PREFIX+V
OUT=ROOT/'local-verification/af-drive-20261214'/V

def lines(items,prefix=''):
    return ''.join(v+'  '+prefix+k+'\n' for k,v in sorted(items.items()))

def add(arc,name,v,executable=False):
    tm=tarfile.TarInfo(name)
    tm.size=len(v)
    tm.mode=0o755 if executable or name.endswith(('.sh','.so')) else 0o644
    arc.addfile(tm,io.BytesIO(v))

def make():
    ref=json.loads((ROOT/'BASELINE.json').read_text())
    old,rel,m=quality.read()
    inherited={}
    if CONTROLS_ONLY:
        player='/system/bin/'+PLAYER
        for key in [player]+[f'/system/lib64/libx2v_quality{f}_20261212b.so' for f in (24,25,30)]:
            inherited[key]=m['runtime'][key]
        with tarfile.open(ROOT/'releases/x2v-20261212b-quality/x2v-20261212b-package.tar') as arc:
            for key,h in inherited.items():
                assert digest(arc.extractfile('payload'+key).read())==h
        files,ma,bins={},dict(player=player),[]
    else:
        files,ma,_,bins=quality.assemble('fast3')
        assert quality.DP==ma['runtime'][ma['player']]
    for i,k in enumerate(bins):
        bins[i]=k.replace(A,V)
        files[bins[i]]=files.pop(k)
        ma['runtime'][bins[i]]=ma['runtime'].pop(k)
    assert ref['version']==m['version']==BASE
    view,sup=af.read_baseline()
    src=ROOT/'releases/x2v-20261213a-shutter'
    for fn in ('session.sh','af-watch.sh'):
        assert digest((src/fn).read_bytes())==m['runtime'][af.PREFIX+af.OLD+'/'+fn]
    ss=af.session((src/'session.sh').read_text()).replace(af.D+'/',D+'/')
    # Enabling SlowBurst before the native warmup selects Still14bitHs(18).
    # Enter it only with the still streams down, before Group 13 is built.
    ss=one(ss,'    [ "$ok" = 1 ] && drive_prepare || ok=0\n','')
    ss=one(ss,'    # Claim the native half', '''    [ "$ok" = 1 ] && drive_prepare || ok=0
    # Claim the native half''')
    ss=one(ss,'        if wait_normal 40 && wait_idle 20; then',r'''        # A new photo service can already be in 18 before the drive is
        # restored. Allow it just during handback, never as a video source.
        restore_groups=$G_NORMAL
        if [ -f "$GUARD_ORIG" ]; then
            G_NORMAL='E_StreamGroup_(Still16bit\(0\)|Still14bitHs\(18\)|Max\(255\))'
        fi
        if wait_normal 40 && wait_idle 20; then
            G_NORMAL=$restore_groups
            if [ -f "$GUARD_ORIG" ] && [ "$(field stream_group)" = 'E_StreamGroup_Still14bitHs(18)' ]; then
                live_view false && wait_idle 10 || log photo_hs_quiesce_failed
            fi''')
    watch=af.watcher((src/'af-watch.sh').read_text())
    sup=af.supervisor(sup).replace(af.D+'/',D+'/')
    sup,gui=af.assets(rel,ref,m,view,sup,BASE,V,D)
    # Use the same executable directory as the shipping 13b. The data
    # partition holds non-executable resources and scripts only.
    old_path=D+'/libx2v_gui_motion_'+V+'.so'
    loader=m['loader'].replace(BASE,V)
    gui[loader]=gui.pop(old_path)
    sup=one(sup,old_path,loader)
    wanted=[] if CONTROLS_ONLY else bins+[ma['player']]
    for dest in bins:
        prev=dest.replace(V,'20261212b')
        ss=one(one(ss,prev,dest),m['runtime'][prev],ma['runtime'][dest])
    assert not any(x in ss+sup for x in [af.D+'/',af.PREFIX+af.OLD+'/'])
    if CONTROLS_ONLY:
        assert all(k in ss+sup for k in inherited)
        assert all(h in ss for k,h in inherited.items() if k!=ma['player'])
    else:
        sup=one(sup,ma['player'].replace(A,'20261212b'),ma['player'])
        assert '20261212b' not in ss+sup
        for f in ('main.qml','ExperimentalVideoUi.qml','X2VMainContent.qml'):
            assert gui[af.G+V+'/'+f]==files[af.G+A+'/'+f]
    pkg={k:files[k] for k in wanted}
    pkg.update(gui)
    pkg.update({D+'/supervisor.sh':sup.encode(),D+'/session.sh':ss.encode(),D+'/af-watch.sh':watch.encode()})
    needed={**inherited,**{k:digest(v) for k,v in pkg.items()}}
    boot=m['boot'].replace(BASE,V)
    stub=m['stub'].replace(BASE,V)
    pkg[boot]=one(old[m['boot']],m['stub'].encode(),stub.encode())
    pkg[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+lines(needed)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+m['stub']+'\nfi\nexec /system/bin/sh '+D+'/supervisor.sh\n').encode()
    assert not (set(pkg)&set(m['runtime']))
    wanted.append(loader)
    return pkg,dict(version=V,requires=BASE,fallback=BASE,boot=boot,stub=stub,loader=loader,player=ma['player'],
        supervisor=D+'/supervisor.sh',session=D+'/session.sh',watch=D+'/af-watch.sh',
        files={k:digest(v) for k,v in pkg.items()},runtime=needed),rel,wanted

def activation(rel,m,wanted,pkg):
    # The verified 14a binaries can be reused. Missing modules may be staged on
    # a fresh 13b body; never overwrite a file from a prior attempt.
    a=(rel/'activate.sh').read_text().replace(BASE,V).replace(af.OLD,BASE).replace('Requires 13a','Requires 13b')
    assert 'LOADER='+m['loader'] in a
    a=one(a,'files=\ncase',r'''files=
reserve() {
    unit=$(stat -f -c %S /system)
    avail=$(stat -f -c %a /system)
    n=0
    for dst in "$@";do
        [ ! -e "$dst" ] && [ ! -e "$dst.pending" ] || fail unexpected_file
        n=$((n + $(stat -c %s "payload$dst") + unit))
    done
    [ "$unit" -gt 0 ] && [ "$((avail * unit))" -gt "$((n + 1048576))" ] || fail system_space
}
case''')
    a=one(a,'''    mv "payload$G" "$G"
    mv "payload$D/supervisor.sh" "$D/supervisor.sh"
    files=$LOADER;;''','''    for dst in '''+' '.join(wanted)+''';do
        if [ -e "$dst" ]; then cmp "payload$dst" "$dst" || fail dependency;else files="$files $dst";fi
    done
    reserve $files "$STUB" "$BOOT"
    awk '$2=="/blackbox" && $4 !~ /(^|,)noexec(,|$)/ {ok=1} END{exit !ok}' /proc/mounts || fail storage
    for dst in "$D/af-watch.sh" "$D/session.sh"; do [ ! -e "$dst" ] || fail stage_exists;done
    mv "payload$G" "$G"
    for dst in "$D/af-watch.sh" "$D/session.sh" "$D/supervisor.sh"; do mv "payload$dst" "$dst";done;;''')
    a=one(a,'    files="$STUB $BOOT";;',r'''    for rate in 24 25 30;do
        [ "$(cat "pass-$rate")" = "PASS-$rate" ] || fail "no_pass_$rate"
    done
    [ "$(cat qa-done)" = PASS ] || fail no_qa
    [ "$(cat accepted-drive)" = PASS ] || fail no_drive
    [ "$(readlink /proc/$(pidof x2v_prr_play_20261214a)/exe)" = "/system/bin/x2v_prr_play_20261214a" ] || fail player
    files="$STUB $BOOT"
    reserve $files;;''')
    a=one(a,'[ "$(stat -f -c %a /system)" -gt 48 ] || fail system_space','''if [ -z "$files" ];then
    sha256sum -c runtime.sha >/dev/null || fail runtime
    echo "OK '''+V+''' $1";exit 0
fi''')
    a=one(a,'    mv "$dest.pending" "$dest"','    mv "$dest.pending" "$dest"\n    restorecon "$dest"\n    cmp "payload$dest" "$dest"')
    return a.replace('x2v_prr_play_20261214a',PLAYER)

def harness(m):
    t=af.OUT
    ix=json.loads((t/'trial.json').read_text())
    with tarfile.open(t/'af-trial.tar') as arc:
        assert digest((t/'af-trial.tar').read_bytes())==ix['sha256']
        for n in ['qa_release.sh','preflight.sh']:
            assert arc.extractfile(ix['folder'][10:]+'/'+n).read()==(t/n).read_bytes()
    preflight=(t/'preflight.sh').read_text()
    assert af.GUARD in preflight
    qa=(t/'qa_release.sh').read_text().replace(af.CAND,V)
    qa=one(qa,'restore) player=x2v_prr_play_20261212b;','restore) player=x2v_prr_play_'+A+';')
    qa=one(qa,'    sha256sum -c trial.sha >/dev/null','    sha256sum -c tools.sha >/dev/null')
    qa=one(qa,'    grep -Fq "$D/libx2v_gui_motion_', '''    [ "$(readlink /proc/$(pidof x2v_prr_play_20261214a)/exe)" = "/system/bin/x2v_prr_play_20261214a" ] || exit 11
    grep -Fq "$D/libx2v_gui_motion_''')
    qa=one(qa,'$D/libx2v_gui_motion_'+V+'.so',m['loader'])
    launch="""#!/system/bin/sh
set -eu
cd """+D+"""
sha256sum -c runtime.sha >/dev/null
exec /system/bin/sh """+m['supervisor']+'\n'
    q=rate_qa.script().replace(af.PREFIX+A,D)
    q=one(q,'/system/lib64/libx2v_gui_motion_'+A+'.so',m['loader'])
    q=one(q,'libx2v_gui_motion_'+A+'.so',m['loader'])
    q=one(q,'libx2v_quality$rate"_'+A+'.so','libx2v_quality$rate"_'+('20261212b' if CONTROLS_ONLY else V)+'.so')
    if CONTROLS_ONLY:
        for line in ("    grep 'X2V_QUALITY ", '    frames=$(get frames ', '    grep -Eq "clock samples=', '    grep -Fq "seen='):
            token,=[s for s in q.splitlines(keepends=True) if s.startswith(line)]
            q=one(q,token,'')
        q=q.replace('x2v_prr_play_20261214a',PLAYER)
        qa=qa.replace('x2v_prr_play_20261214a',PLAYER)
    q=one(q,'E_DriveModes_SelfTimer(2)','E_DriveModes_SlowBurst(6)')
    q=one(q,'drive-before-video)" = 0','drive-before-video)" = slow6:0')
    q=one(q,'    command start','''    sh ./preflight.sh video >"rate$rate-focus"
    cp runtime.sha sha.qa
    command start''')
    q=one(q,'    command video_off;wait_photo','''    sh ./preflight.sh video >"rate$rate-end-focus"
    command video_off;wait_photo''')
    q=one(q,'old_tv=76','old_tv=')
    q=one(q,'            timeout 4 odindb-send -s camera -p tv_selected -- "$old_tv"', '            [ -z "$old_tv" ] || timeout 4 odindb-send -s camera -p tv_selected -- "$old_tv"')
    return {'qa_release.sh':qa,'launch.sh':launch,'qa_rates.sh':q,'preflight.sh':preflight}

def build():
    pkg,m,rel,wanted=make()
    assert not (OUT/'device-staged').exists()
    OUT.mkdir(exist_ok=True)
    ui=OUT/'ui'
    ui.mkdir(exist_ok=True)
    tools=harness(m)
    tools['activate.sh']=activation(rel,m,wanted,pkg)
    tools['runtime.sha']=lines(m['runtime'])
    tools['payload.sha']=lines(m['files'],'payload')
    # Keep the diagnostics separate from the permanent package.
    payload='x2v-'+V+'-package.tar'
    with tarfile.open(OUT/payload,'w',format=tarfile.USTAR_FORMAT) as arc:
        for k,v in sorted(pkg.items()):
            assert k.startswith(('/system/','/blackbox/')) and '..' not in k
            assert all(code not in v for code in (b'G50_T(',b'quality.bin',b'X2V_BENCH_DR'))
            if k.endswith('.sh'):subprocess.run(['sh','-n'],input=v,check=True)
            if k.startswith(af.G):(ui/Path(k).name).write_bytes(v)
            add(arc,'payload'+k,v,k==m['player'])
            if k.startswith(D+'/') and k.endswith('.sh'):(OUT/Path(k).name).write_bytes(v)
    m.update(package=payload,sha256=digest((OUT/payload).read_bytes()))
    tools['manifest.json']=json.dumps(m,indent=2)+'\n'
    tools['tools.sha']=lines({k:digest(v.encode()) for k,v in tools.items()})
    for k,v in tools.items():
        if k.endswith('.sh'):subprocess.run(['sh','-n'],input=v.encode(),check=True)
        (OUT/k).write_text(v)
    for name in ('main.qml','X2VLiveViewImage.qml','X2VMainContent.qml','ExperimentalVideoUi.qml'):
        subprocess.run([Path(sys.executable).with_name('pyside6-qmlformat'),ui/name],stdout=subprocess.DEVNULL,check=True)
    subprocess.run(['node',ROOT/'native-video/product/verify_keys.js',ui],check=True)
    tx=OUT/'transfer.tar'
    with tarfile.open(tx,'w',format=tarfile.USTAR_FORMAT) as arc:
        for k,v in sorted(tools.items()):add(arc,k,v.encode())
        for k,v in sorted(pkg.items()):add(arc,'payload'+k,v,k==m['player'])
    info=dict(version=V,sha256=digest(tx.read_bytes()),package=m['sha256'],members=len(pkg)+len(tools))
    (OUT/'delivery.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info)

if __name__=='__main__':build()
