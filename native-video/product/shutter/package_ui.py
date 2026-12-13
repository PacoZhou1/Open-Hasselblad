"""Keep the working shutter guard and ship only a new video drive presentation."""
from package import PKG,BASE,OUT,HERE,ROOT,one,D
import hashlib,sys,tarfile,json,subprocess,io
from pathlib import Path
S=ROOT/'releases/x2v-20261213b-drive'
V='20261213b'
G='/blackbox/x2v-native-20261011/gui-tracking-'
R='/blackbox/x2v-shutter-'+V
def patches(gui):
    a=gui['DriveAttach.qml'].decode()
    a=one(a,'    function chooseVideoMode', (HERE/'drive-ui.inc').read_text()+'\n    function chooseVideoMode')
    a=one(a,'if (!stockRoot) { detach();','if (!stockRoot) { driveExtra = null; driveControl = null; detach();')
    a=one(a,'drive = null, n = 0','drive = null, control = null, n = 0')
    a=one(a,'            ++n;','''            ++n;
            if (item.objectName === "ControlScreen_driveControl" && (!control || item.visible)) control = item;''')
    a=one(a,'        attachDrive(drive);','        if (driveControl !== control) driveControl = control;\n        var parts = control && control.extraContent;\n        var extra = parts && parts.length && parts[0] && ("active" in parts[0]) ? parts[0] : null;\n        if (driveExtra !== extra) driveExtra = extra;\n        attachDrive(drive);')
    gui['DriveAttach.qml']=a.encode()
    grid=gui["VideoDriveGrid.qml"].decode()
    gui["VideoDriveGrid.qml"]=one(grid,"width: parent.width; height: 110","width: parent ? parent.width : 0; height: 110").encode()
    def mod(n,x,y):
        gui[n]=one(gui[n].decode(),x,y).encode()
    mod('X2VLiveViewImage.qml','    X2VLiveViewOverlay {','    X2VLiveViewOverlay {\n        videoDriveActive: touchVot.videoMode')
    o='X2VLiveViewOverlay.qml'
    mod(o,'    property bool videoAfNavigation: false','    property bool videoDriveActive: false\n    property bool videoAfNavigation: false')
    mod(o,'active: root.infoVisible && root.viewModel.isDriveModeWithTimer','active: !root.videoDriveActive && root.infoVisible && root.viewModel.isDriveModeWithTimer')
    mod(o,'id: driveModeIndicator\n        visible: {','id: driveModeIndicator\n        visible: {\n            if (root.videoDriveActive) return false')
def sha(b):return hashlib.sha256(b).hexdigest()
def data():
    idx=json.loads((BASE/'manifest.json').read_text())
    src={}
    with tarfile.open(PKG) as t:
        for p,h in idx['files'].items():
            b=t.extractfile('payload'+p).read()
            assert sha(b)==h
            src[p]=b
    gui={p.split(G+'20261212b/')[1]:b for p,b in src.items() if p.startswith(G)}
    patches(gui)
    files={G+V+'/'+n:b for n,b in gui.items()}
    # Same path specialization as the 12b product packager, our extension only.
    name=idx['loader']
    old=src[name]
    new=name.replace("20261212b",V)
    a,b=[('gui-tracking-'+v).encode('utf-16le') for v in ('20261212b',V)]
    files[new]=one(old,a,b)
    assert one(files[new],b,a)==old
    # Keep all supervision/AF/recording logic from the verified 13a build.
    sup=(OUT/'supervisor.sh').read_text().replace(G+'20261212b',G+V)
    sup=one(one(sup,name,new),sha(old),sha(files[new]))
    files[R+'/supervisor.sh']=sup.encode()
    needed={k:sha(b) for k,b in files.items()}
    needed.update({k:sha(b) for k,b in src.items() if k.startswith(('/system/bin/x2v_prr_play_','/system/lib64/libx2v_quality'))})
    for n in ('session.sh','af-watch.sh'):
        needed[D+'/'+n]=sha((OUT/n).read_bytes())
    boot=idx['boot'].replace("20261212b",V)
    stub='/system/etc/x2v/x2v_video_supervisor_'+V+'.sh'
    files[boot]=(OUT/'x2v_product_boot_20261213a.sh').read_bytes().replace(b'20261213a',V.encode())
    content=''.join(h+'  '+p+'\n' for p,h in sorted(needed.items()))
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+content+
        'X2V_FILES\nthen\n    exec /system/bin/sh /system/etc/x2v/x2v_video_supervisor_20261213a.sh\nfi\nexec /system/bin/sh '+R+'/supervisor.sh\n').encode()
    return files,needed,boot,stub,new
def package():
    files,needed,boot,stub,new=data()
    staging=ROOT/'local-verification/shutter-20261213/ui'
    S.mkdir(exist_ok=True)
    manifest=dict(version=V,requires='20261213a',fallback='20261213a',boot=boot,stub=stub,loader=new,
        supervisor=R+'/supervisor.sh',files={p:sha(b) for p,b in files.items()},runtime=needed)
    with tarfile.open(S/('x2v-'+V+'-package.tar'),'w',format=tarfile.USTAR_FORMAT) as t:
        for p,b in sorted(files.items()):
            dest=staging/('payload'+p)
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
            if dest.name in ('DriveAttach.qml','VideoDriveGrid.qml','X2VLiveViewImage.qml','X2VLiveViewOverlay.qml'):
                subprocess.run([Path(sys.executable).with_name('pyside6-qmlformat'),dest],stdout=subprocess.DEVNULL,check=True)
            if p.endswith('.sh'):subprocess.run(['sh','-n'],input=b,check=True)
            m=tarfile.TarInfo('payload'+p);m.size=len(b);m.mode=0o755 if p.endswith(('.sh','.so')) else 0o644
            t.addfile(m,io.BytesIO(b))
    for name,table in [('payload',manifest['files']),('runtime',needed)]:
        (S/(name+'.sha')).write_text(''.join(h+'  '+('payload' if name=='payload' else '')+p+'\n' for p,h in sorted(table.items())))
    (S/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
if __name__=='__main__':package()
