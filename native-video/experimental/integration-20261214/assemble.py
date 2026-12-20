"""Build one offline trial archive from 14h. Does not connect or install."""
from pathlib import Path
import io,sys,tarfile,hashlib,json,subprocess,importlib.util,shutil
HERE=Path(__file__).resolve().parent
EX=HERE.parent
ROOT=EX.parents[1]
B=ROOT/'local-verification/remaining-20261214'
VERSION='20261214j'
OUT=B/VERSION
QUALITY=EX/'highiso-strong-20261214'
RR=EX/'record-response-20261214'
USB=EX/'usb-auto-20261214'
PARENT='20261214h'
COMMON_MAP='/blackbox/x2v-native-20261011/product/mode21-extra-v1.bin'
def module(name,path):
    sp=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return mod
record=module('record',RR/'candidate.py')
usb=module('usb',USB/'candidate.py')
def sha(b):return hashlib.sha256(b).hexdigest()
def run(a,**options):
    subprocess.run([str(v) for v in a],check=True,cwd=ROOT,**options)

def compile_quality():
    sys.path.insert(0,str(QUALITY))
    import guided,supplement
    def install(base,out,rate):
        guided.patch(base,out,rate)
        src=out/'resident.c'
        src.write_text(record.one(src.read_text(),supplement.MAP,COMMON_MAP))
        q=B/'guided'/str(rate)
        assert src.read_text().replace(COMMON_MAP,supplement.MAP)==(q/'resident.c').read_text()
        assert all(sha(h.read_bytes())==sha((q/h.name).read_bytes()) for h in out.glob('*.h'))
    for fps in (30,25,24):
        guided.compile_case(fps,'integrated',install)

def assemble():
    m,old=record.read()
    assert record.OLD==m['version']==PARENT
    if (OUT/'staged').exists():raise ValueError('sealed')
    OUT.mkdir(exist_ok=True,parents=True)
    root=OUT/'ui';root.mkdir(exist_ok=True)
    view=record.GUI+PARENT+'/'
    ui={Path(k).name:v.decode() for k,v in old.items() if k.startswith(view) and k.endswith(('.qml','.js'))}
    fresh=usb.update(record.patches(ui.copy()))
    changes={k for k,v in fresh.items() if ui.get(k)!=v}
    assert changes=={'UsbPolicy.js','ExperimentalVideoSettings.qml','ExperimentalVideoUi.qml',
        'main.qml','RecordingOverlay.qml','VideoTouchTracking.qml','X2VLiveViewImage.qml'},changes
    dest=record.GUI+VERSION+'/'
    files={dest+k:s.encode() for k,s in fresh.items()}
    for k,v in old.items():
        if k.startswith(view):files.setdefault(k.replace(view,dest),v)
    for k,v in files.items():
        f=root/Path(k).name
        f.write_bytes(v)
        if f.name in changes and f.suffix=='.qml':
            run([ROOT/'.venv/bin/pyside6-qmlformat',f],stdout=subprocess.DEVNULL)
    loader=m['loader']
    newloader=loader.replace(PARENT,VERSION)
    files[newloader]=record.one(old[loader],view[:-1].encode('utf-16le'),dest[:-1].encode('utf-16le'))
    supervisor=record.supervisor(old[m['supervisor']].decode())
    supervisor=record.one(supervisor,m['runtime'][loader],sha(files[newloader]))
    session=record.session(old[m['session']].decode())
    for fps in (24,25,30):
        d=B/'integrated'/str(fps)
        q=json.loads((d/'receipt.json').read_text())
        lib=(d/f'quality{fps}.so').read_bytes()
        assert q['sha256']==sha(lib) and q['elf_abi_match'] and q['fps']==fps
        assert COMMON_MAP.encode() in lib and b'/quality.bin' not in lib
        old_lib=f'/system/lib64/libx2v_quality{fps}_20261212b.so'
        new_lib=old_lib.replace('20261212b',VERSION)
        session=record.one(session,old_lib,new_lib)
        session=record.one(session,m['runtime'][old_lib],q['sha256'])
        files[new_lib]=lib
    # The focus-state and quiet markers are optional. Shell redirections
    # are applied from left to right; silence missing markers before open.
    watch=record.one(old[m['watch']].decode(),
        'read -r FILE_TEXT < "$1" 2>/dev/null || true',
        'read -r FILE_TEXT 2>/dev/null < "$1" || true')
    for role,text in [('session',session),('supervisor',supervisor),('watch',watch)]:
        key=m[role].replace(PARENT,VERSION)
        files[key]=text.replace(PARENT,VERSION).encode()
        f=OUT/Path(key).name
        f.write_bytes(files[key]);run(['sh','-n',f])
    assert not (set(files)&(set(m['files'])|set(m['runtime'])))
    player=m['player']
    assert player=='/system/bin/x2v_prr_play_20261212b'
    targets={k:sha(b) for k,b in files.items()}
    archive=OUT/('x2v-'+VERSION+'-trial.tar')
    pending=archive.with_suffix('.pending')
    with tarfile.open(pending,'w',format=tarfile.USTAR_FORMAT) as pack:
        for k,b in sorted(files.items()):
            assert k.startswith((dest,record.D+VERSION+'/','/system/lib64/libx2v_'))
            assert '..' not in k and (k.endswith(('.sh','.qml','.js','.so','.png','.svg')) or
                                     (k==dest+'PRODUCT_GUI.installed' and not b))
            assert not any(x in b for x in (b'x2v-qa-1214',b'20261214g/',b'20261214i/',b'x2v_testplay_',b'qah30_'))
            item=tarfile.TarInfo('payload'+k);item.size=len(b)
            item.mode=0o755 if k.endswith('.sh') else 0o644
            pack.addfile(item,io.BytesIO(b))
    with tarfile.open(pending) as pack:
        assert len(pack.getmembers())==len(targets)
        assert {p.name[7:]:sha(pack.extractfile(p).read()) for p in pack.getmembers()}==targets
    verified=json.loads((record.RELEASE/'verification.json').read_text())
    assert verified['version']==PARENT and verified['installed']
    pending.replace(archive)
    receipt=dict(version=VERSION,stage='offline trial',boot_entry=False,installed=False,
        parent=PARENT,parent_sha=m['sha256'],model=verified['model'],firmware=verified['firmware'],
        package=archive.name,sha256=sha(archive.read_bytes()),files=targets,
        inherited={player:m['runtime'][player]},body_map={'path':COMMON_MAP,'included':False},
        usb_auto_default=False,ui_changes=sorted(changes),fps=[24,25,30])
    (OUT/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(archive,receipt['sha256'][:12],len(targets),'entries; no boot file')
if __name__=='__main__':
    if '--reuse' not in sys.argv:compile_quality()
    assemble()
