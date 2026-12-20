"""Independent GUI test from the sealed 14j archive, no boot selector."""
import sys,tarfile,subprocess,io,re
from pathlib import Path
from prepare_test import ROOT,B,W,J,M,sha,hashes,single
sys.path.insert(0,str(ROOT/'native-video/experimental/usb-auto-20261214'))
import dialog

def build(tag='usbl'):
    assert re.fullmatch('usb[l-z]',tag)
    meter=tag in ('usbm','usbn','usbo')
    if meter:
        sys.path.insert(0,str(ROOT/'native-video/experimental/preview-player-20261214'))
        import display_trial
    if tag=='usbp':
        sys.path.insert(0,str(ROOT/'native-video/experimental/transition-20261214'))
        import early
    d=W/tag;d.mkdir(exist_ok=True)
    assert not (d/'staged').exists()
    prefix='/blackbox/x2v-native-20261011/gui-tracking-20261214j'
    base='/blackbox/x2v-shutter-20261214j'
    dest=base+'/'+tag
    gui='gui-t-20261214'+tag[-1]
    view=dest+'/'+gui
    assert len(view)==len(prefix)
    orig='/system/lib64/libx2v_gui_motion_20261214j.so'
    lib=orig.replace('20261214j','20261214'+tag[-1])
    arc=J/M['package'];assert sha(arc.read_bytes())==M['sha256']
    files={}
    with tarfile.open(arc) as t:
        for f in t:
            key=f.name[len('payload'):]
            assert key in M['files']
            binary=t.extractfile(f).read()
            assert sha(binary)==M['files'][key]
            if key==orig:
                files['loader.so']=single(binary,prefix.encode('utf-16le'),view.encode('utf-16le'))
            if key.startswith(prefix+'/'):
                rel=key.replace(prefix,gui)
                if rel==gui+'/main.qml':binary=dialog.patch_main(binary.decode()).encode()
                if meter and rel.endswith('.qml'):
                    binary=display_trial.patch(Path(rel).name,binary.decode(),single).encode()
                    if tag in ('usbn','usbo'):
                        import screen
                        binary=screen.gui(Path(rel).name,binary.decode()).encode()
                if tag=='usbp' and rel.endswith('.qml'):
                    binary=early.gui(Path(rel).name,binary.decode(),single).encode()
                files[rel]=binary
    digest=sha(files['loader.so'])
    sup=(J/'supervisor.sh').read_bytes()
    assert sha(sup)==M['files'][base+'/supervisor.sh']
    s=dialog.patch_supervisor(sup.decode())
    for a,b in [(orig,lib),(M['files'][orig],digest),('$ROOT/gui-tracking-20261214j',view)]:
        s=single(s,a,b)
    if tag=='usbp':
        t=(W/'turnl'/'supervisor.sh').read_text()
        for key in ('LOADER=','LOADER_SHA=','until [ "$(getprop init.svc.camera-service)"'):
            t=single(t,next(j for j in t.splitlines() if j.startswith(key)),next(j for j in s.splitlines() if j.startswith(key)))
        s=early.supervisor(t,single)
        files[gui+'/FirstReceipt.js']=(early.HERE/'FirstReceipt.js').read_bytes()
    files['supervisor.sh']=s.encode()
    rt={dest+'/'+name:sha(b) for name,b in files.items()}
    rt[lib]=digest
    for f in ['preflight.sh','launch.sh','qa_release.sh']:
        src=(W/'usbk'/f).read_text().replace(base+'/usbk',dest)
        if f=='qa_release.sh':
            assert 'Q=/blackbox/x2v-shutter-20261214h/supervisor.sh' in src
            src=single(src,orig,lib)
            if meter or tag=='usbp':
                src=single(src,'Q=/blackbox/x2v-shutter-20261214h/supervisor.sh','Q='+base+'/usbl/supervisor.sh')
                src=single(src,'libx2v_gui_motion_20261214h.so','libx2v_gui_motion_20261214l.so')
                src=single(src,'cd "$D"\nsha256sum','cd "$D"\nsha256sum -c '+base+'/usbl/runtime.sha >/dev/null\nsha256sum')
        if tag=='usbp' and f=='qa_release.sh':
            src=single(src,'cd "$D"\nsha256sum','cd "$D"\nsha256sum -c '+base+'/turnl/runtime.sha >/dev/null\nsha256sum')
        files[f]=src.encode()
    slot=(B/'trial/module-slot.sh').read_text()
    for key,value in [('D',dest),('src',dest+'/loader.so'),('new',lib),('hex',digest)]:
        slot,n=re.subn('(?m)^'+key+'=.*$',key+'='+value,slot); assert n==1
    files['slot.sh']=slot.encode()
    files['runtime.sha']=hashes(rt).encode()
    files['tools.sha']=hashes({k:sha(v) for k,v in files.items()}).encode()
    with tarfile.open(d/'qa.tar','w',format=tarfile.USTAR_FORMAT) as tar:
        for k,b in files.items():
            path=d/k;path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(b)
            if k.endswith('.sh'):subprocess.run(['sh','-n',path],check=True)
            if k.endswith('/main.qml'):
                subprocess.run([ROOT/'.venv/bin/pyside6-qmlformat',path],check=True,stdout=subprocess.DEVNULL)
            m=tarfile.TarInfo(k);m.size=len(b);m.mode=0o644
            tar.addfile(m,io.BytesIO(b))
    print(tag,len(files),sha((d/'qa.tar').read_bytes())[:16],view)
if __name__=='__main__':build(*sys.argv[1:])
