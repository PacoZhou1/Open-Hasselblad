"""Offline 13b -> 14a release candidate. No device I/O or baseline changes."""
import sys,hashlib,io,json,tarfile,subprocess,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'native-video/product/shutter'))
from menu_candidate import menu,read_baseline,one,align_boot
P='20261213b'
V='20261214a'
G='/blackbox/x2v-native-20261011/gui-tracking-'
R='/blackbox/x2v-shutter-'
S='/system/etc/x2v/'
L='/system/lib64/'
T=ROOT/'local-verification'
OLD=T/'oem-dark-13b-20261213'
CB=T/'quality-20261214'
DST=CB/('release-'+V)
DR=T/'dr-curve-20261214/player/x2v_prr_play'
# Promote only after the neutral-wall and coloured light cases both pass.
DP='f5d85c6bea6078256c1ed9140807de9022c06912ef71eda0d174227d71b5bca1'
def h(v):return hashlib.sha256(v).hexdigest()
def read():
    b=json.loads((ROOT/'BASELINE.json').read_text())
    rel=ROOT/b['release']
    m=json.loads((rel/'manifest.json').read_text())
    assert b['version']==m['version']==P and h((rel/b['package']).read_bytes())==b['sha256']
    with tarfile.open(rel/b['package']) as t:
        files={n:t.extractfile('payload'+n).read() for n in m['files']}
    assert {n:h(v) for n,v in files.items()}==m['files']
    return files,rel,m
def assemble(build):
    old,rel,m=read()
    ui,sup=read_baseline()
    changes=menu(ui)
    for k,v in changes.items():
        actual=(T/'full50-20261214/menu'/k).read_text()
        if k=='main.qml':
            actual=one(actual,'''        root.uiLog("menu_half_probe", {state:root.stockState(),ready:bodyKeys.hardwareShutterReady,
            settings:root.settingsOpen, pending:root.videoMenuPending,
            busy:!profileSelection.canRecord, mode:rec.mode, popup:FocusProxy.Gui.popup_state});

''','')
            actual=one(actual,'halfVersion:1,menuHeld:root.menuHeld,menuDrain:root.menuDrain,','')
        assert actual==v
    files={p.replace(G+P,G+V):v for p,v in old.items() if p.startswith(G+P+'/')}
    files.update({G+V+'/'+n:x.encode() for n,x in changes.items()})
    oldldr=m['loader']
    loader=oldldr.replace(P,V)
    a,b=[('gui-tracking-'+v).encode('utf-16le') for v in (P,V)]
    files[loader]=one(old[oldldr],a,b)
    assert one(files[loader],b,a)==old[oldldr]
    sup=align_boot(sup)
    prv=R+'20261213a/session.sh'
    sess=(OLD/'session.sh').read_text()
    assert h(sess.encode())==m['runtime'][prv]
    bins=[]
    for fps in (24,25,30):
        base=CB/build/str(fps)
        j=json.loads((base/'receipt.json').read_text())
        k=L+f'libx2v_quality{fps}_20261212b.so'
        n=k.replace('20261212b',V)
        v=(base/f'quality{fps}.so').read_bytes()
        assert not j['probe'] and not j.get('metrology') and j['fps']==fps and j['elf_abi_match']
        assert j['base']==m['runtime'][k] and h(v)==j['sha256']
        assert all(x not in v for x in (b'/quality.bin',b'X2V_BENCH_DR',b'MODE21_G50')) and b'X2V_QUALITY v14' in v
        mode=('D' if fps==30 else 'C')+str(fps)
        assert ('MODE21_'+mode+'_V1').encode() in v
        sess=one(one(sess,k,n),j['base'],h(v))
        files[n]=v
        bins.append(n)
    files[R+V+'/session.sh']=sess.encode()
    player='/system/bin/x2v_prr_play_'+V
    if DP:
        files[player]=DR.read_bytes()
        assert h(files[player])==DP
    else:
        path='/system/bin/x2v_prr_play_20261212b'
        with tarfile.open(ROOT/'releases/x2v-20261212b-quality/x2v-20261212b-package.tar') as t:
            files[player]=t.extractfile('payload'+path).read()
        assert h(files[player])==m['runtime'][path]
    assert files[player][:4]==b'\x7fELF'
    for src,dst in ((G+P,G+V), (oldldr,loader), (h(old[oldldr]),h(files[loader])), (prv,R+V+'/session.sh'),('/system/bin/x2v_prr_play_20261212b',player)):
        # The stock GUI entry gate is expressed using $ROOT.
        if src==G+P:src,dst='gui-tracking-'+P,'gui-tracking-'+V
        sup=one(sup,src,dst)
    assert not any(v in sup for v in ('20261212b','20261213a','20261213b'))
    supervisor=R+V+'/supervisor.sh'
    files[supervisor]=sup.encode()
    needed={k:h(v) for k,v in files.items()}
    watch=R+'20261213a/af-watch.sh'
    assert watch in sess
    needed[watch]=m['runtime'][watch]
    boot=m['boot'].replace(P,V)
    stub=m['stub'].replace(P,V)
    files[boot]=one(old[m['boot']],m['stub'].encode(),stub.encode())
    lines=''.join(v+'  '+n+'\n' for n,v in sorted(needed.items()))
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+lines+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+m['stub']+'\nfi\nexec /system/bin/sh '+supervisor+'\n').encode()
    return files,dict(version=V,requires=P,fallback=P,boot=boot,stub=stub,loader=loader,player=player,
        supervisor=supervisor,session=R+V+'/session.sh',files={k:h(v) for k,v in files.items()},runtime=needed),rel,bins

def scripts(rel,m,bins,files):
    def move(name):
        return (rel/name).read_text().replace(P,V).replace('20261213a',P).replace('Requires 13a','Requires 13b')
    activate=move('activate.sh')
    activate=one(activate,'    files=$LOADER;;','''    mv "payload$D/session.sh" "$D/session.sh"
    files="$LOADER '''+m['player']+' '+' '.join(bins)+'";;')
    activate=one(activate,'[ "$(stat -f -c %a /system)" -gt 48 ] || fail system_space',
    '''unit=$(stat -f -c %S /system)
avail=$(stat -f -c %a /system)
[ "$unit" -gt 0 ] && [ "$((avail*unit))" -gt '''+str(sum(len(v) for n,v in files.items() if n.startswith('/system/'))+3*1024**2)+''' ] || fail system_space''')
    activate=one(activate,'    files="$STUB $BOOT";;',r'''    for rate in 24 25 30; do
        [ "$(cat "pass-$rate")" = "PASS-$rate" ] || fail "no_pass_$rate"
    done
    timeout 4 odindb-send -s camera -p drive_mode | grep -Fq 'E_DriveModes_Single(0)' || fail drive
    [ "$(readlink /proc/$(pidof x2v_prr_play_20261214a)/exe)" = "/system/bin/x2v_prr_play_20261214a" ] || fail player
    files="$STUB $BOOT";;''')
    activate=one(activate,'    mv "$dest.pending" "$dest"','    mv "$dest.pending" "$dest"\n    restorecon "$dest"\n    cmp "payload$dest" "$dest"')
    qa=move('qa_release.sh')
    qa=one(qa,'restore) player=x2v_prr_play_20261212b;',f'restore) player=x2v_prr_play_{V};')
    qa=one(qa,'echo READY > "runtime-$1"',r'''if [ "$1" = test ]; then
    grep -Fq /system/lib64/libx2v_gui_motion_20261214a.so /proc/$(pidof camera-gui)/maps
    [ "$(readlink /proc/$(pidof x2v_prr_play_20261214a)/exe)" = /system/bin/x2v_prr_play_20261214a ]
fi
echo READY > "runtime-$1"''')
    from rate_qa import script
    return {'activate.sh':activate,'qa_release.sh':qa,'qa_rates.sh':script()}

def build(name='fast2'):
    files,m,rel,bins=assemble(name)
    dst=DST
    assert not (dst/'device-staged').exists()
    dst.mkdir(parents=True,exist_ok=True)
    p=dst/('x2v-'+V+'-package.tar')
    with tarfile.open(p,'w',format=tarfile.USTAR_FORMAT) as arc:
        for n,b in sorted(files.items()):
            assert n.startswith(('/system/','/blackbox/')) and '..' not in n
            tm=tarfile.TarInfo('payload'+n)
            tm.size=len(b)
            tm.mode=0o755 if n.endswith(('.so','.sh')) or n==m['player'] else 0o644
            if n.endswith('.sh'):subprocess.run(['sh','-n'],input=b,check=True)
            arc.addfile(tm,io.BytesIO(b))
            if n.startswith(G):
                folder=dst/'ui'
                folder.mkdir(exist_ok=True)
                (folder/Path(n).name).write_bytes(b)
    for k in ('X2VMainContent.qml','main.qml','ExperimentalVideoUi.qml'):
        subprocess.run([Path(sys.executable).with_name('pyside6-qmlformat'),dst/'ui'/k],stdout=subprocess.DEVNULL,check=True)
    subprocess.run(['node',ROOT/'native-video/product/verify_keys.js',dst/'ui'],check=True)
    for k,v in scripts(rel,m,bins,files).items():
        (dst/k).write_text(v)
        subprocess.run(['sh','-n',dst/k],check=True)
    for k,pre in [('files','payload'),('runtime','')]:
        (dst/(pre or 'runtime')).with_suffix('.sha').write_text(''.join(v+'  '+pre+n+'\n' for n,v in sorted(m[k].items())))
    m['sha256']=h(p.read_bytes())
    m['package']=p.name
    m['curve_candidate']=DP
    (dst/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
    print(p.name,m['sha256'][:12],len(files),'files',p.stat().st_size,'bytes')
if __name__=='__main__':build(*sys.argv[1:])
