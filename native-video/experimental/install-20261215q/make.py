"""Package the measured Q stack using the existing 14h boot/rollback path.
This module is intentionally host-only. No device, client or recording commands.
"""
import hashlib, io, json, re, subprocess, tarfile, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
OLD='20261214h'
V='20261215q'
P=ROOT/'local-verification/remaining-20261214'/V
A=ROOT/'releases/x2v-20261214h-controls'
B=ROOT/'local-verification/installation-20261215q'
OUT=B/'package'
R='/blackbox/x2v-shutter-'+V
G='/blackbox/x2v-native-20261011/gui-tracking-'+V
BASE='/blackbox/x2v-shutter-20261214j'
GUI0=BASE+'/usbp/gui-t-20261214p'
LOADER='/system/lib64/libx2v_gui_motion_'+V+'.so'
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def hashes(items,prefix=''):return ''.join(v+'  '+prefix+k+'\n' for k,v in sorted(items.items()))
def one(t,k,r):
    assert t.count(k)==1,k
    return t.replace(k,r)
def fresh(s):return s.replace(OLD,V).replace('20261213b',OLD)
def payload():
    m=read(A/'manifest.json');q=read(P/'manifest.json')
    assert m['version']==q['parent']==OLD and q['version']==V
    assert not q['boot_entry'] and not q['private_map']
    assert sha((A/m['package']).read_bytes())==m['sha256']=='007e84a1cd9b0c9a3d33f2387d9664efc43e286f2a9097962b9e51d07f0b9840'
    assert sha((P/q['package']).read_bytes())==q['sha256']=='375f7d1ddc9fd6cc69565abb9ca22ef349e2675d6bdf57f9169b5373a3063bf5'
    with tarfile.open(P/q['package']) as a:
        src={f.name[7:]:a.extractfile(f).read() for f in a}
    assert {k:sha(v) for k,v in src.items()}==q['files'] and len(src)==51
    gui='/system/lib64/libx2v_gui_motion_20261214p.so'
    assert len(GUI0)==len(G)
    # The only change to our Qt loader is its equal-length resource URL.
    loader=one(src[gui],GUI0.encode('utf-16le'),G.encode('utf-16le'))
    paths={gui:LOADER,BASE+'/turnq/supervisor.sh':R+'/supervisor.sh',
           BASE+'/turnq/session.sh':R+'/session.sh',BASE+'/turnl/flat.awk':R+'/flat.awk',
           BASE+'/af-watch.sh':R+'/af-watch.sh'}
    for k in src:
        if k.startswith(GUI0+'/'):paths[k]=G+k[len(GUI0):]
        elif k.startswith('/system/lib64/libx2v_quality'):
            paths[k]=re.sub(r'202612(15v|14j)\.so$',V+'.so',k)
        elif k.startswith('/system/bin/x2v_'):paths[k]=k
    assert set(paths)==set(src) and len(set(paths.values()))==len(src)
    pkg={paths[k]:b for k,b in src.items()}
    pkg[LOADER]=loader
    for file in ('session.sh','supervisor.sh'):
        s=pkg[R+'/'+file].decode()
        for old,new in paths.items():
            if old!=new:s=s.replace(old,new)
        s=s.replace(q['files'][gui],sha(loader))
        assert BASE not in s and '20261215v' not in s and '20261214p' not in s
        pkg[R+'/'+file]=s.encode()
    assert all(k.encode() in pkg[R+'/session.sh'] and sha(b).encode() in pkg[R+'/session.sh']
               for k,b in pkg.items() if 'libx2v_quality' in k)
    assert {m['player']:m['runtime'][m['player']]}==q['player']
    runtime={**q['player'],**{k:sha(b) for k,b in pkg.items()}}
    with tarfile.open(A/m['package']) as a:
        boot=a.extractfile('payload'+m['boot']).read()
    assert sha(boot)==m['files'][m['boot']]
    stub=fresh(m['stub'])
    pkg[fresh(m['boot'])]=one(boot,m['stub'].encode(),stub.encode())
    pkg[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(runtime)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+m['stub']+'\nfi\nexec /system/bin/sh '+R+'/supervisor.sh\n').encode()
    assert not set(pkg)&set(m['runtime']) and not any('extra-v1' in k for k in pkg)
    assert all(sha(pkg[paths[k]])==h for k,h in q['files'].items()
               if k not in (gui,BASE+'/turnq/supervisor.sh',BASE+'/turnq/session.sh'))
    return pkg,dict(version=V,requires=OLD,fallback=OLD,boot=fresh(m['boot']),stub=stub,
        parent_sha=m['sha256'],trial_sha=q['sha256'],loader=LOADER,player=m['player'],
        session=R+'/session.sh',supervisor=R+'/supervisor.sh',watch=R+'/af-watch.sh',
        runtime=runtime,files={k:sha(v) for k,v in pkg.items()},private_map_included=False,
        rates=[24,25,30],firmware='1.3.16.2')
def installers(m):
    for k in ('activate.sh','launch.sh','qa_release.sh','preflight.sh'):
        assert sha((A/k).read_bytes())+'  '+k in (A/'tools.sha').read_text().splitlines()
    a=fresh((A/'activate.sh').read_text())
    bins=sorted(k for k in m['runtime'] if k.startswith('/system/') and k!=m['player'])
    assert len(bins)==6
    a=one(a,'for dst in '+LOADER+';do','for dst in '+' '.join(bins)+';do')
    a=one(a,'    mv "payload$G" "$G"','''    [ ! -e "$D/flat.awk" ] || fail stage_exists
    mv "payload$D/flat.awk" "$D/flat.awk"
    mv "payload$G" "$G"''')
    a=one(a,'current_photo\nhealth\n','''current_photo
health
sha256sum -c tools.sha >/dev/null || fail tools
sha256sum -c /blackbox/x2v-shutter-20261214h/runtime.sha >/dev/null || fail fallback
''')
    a=one(a,'    [ "$(cat accepted-drive)" = PASS ] || fail no_drive','''    [ "$(cat accepted-drive)" = PASS ] || fail no_drive
    sh ./preflight.sh stock >/dev/null || fail not_photo''')
    a=one(a,'echo "OK '+V+' $1"\n','''sync
echo "OK '''+V+''' $1"
''')
    qa=fresh((A/'qa_release.sh').read_text())
    qa=one(qa,'cd "$D"\ncase', 'cd "$D"\nsha256sum -c /blackbox/x2v-shutter-20261214h/runtime.sha >/dev/null\ncase')
    qa=one(qa,'restore) player=x2v_prr_play_20261212b; next="$Q"; want="$Q"; alt="$STUB";;',
        'restore) player=x2v_prr_play_20261212b; next="$Q"; want="$Q"; alt="$Q";;')
    return {'activate.sh':a,'qa_release.sh':qa,'launch.sh':fresh((A/'launch.sh').read_text()),
            'preflight.sh':(A/'preflight.sh').read_text(),'runtime.sha':hashes(m['runtime']),
            'payload.sha':hashes(m['files'],'payload')}
def archive(items):
    b=io.BytesIO()
    with tarfile.open(fileobj=b,mode='w',format=tarfile.USTAR_FORMAT) as t:
        for k,v in sorted(items.items()):
            assert not k.startswith('/') and '..' not in k
            item=tarfile.TarInfo(k);item.size=len(v)
            item.mode=0o755 if k.endswith(('.sh','.so')) or '/system/bin/' in k else 0o644
            t.addfile(item,io.BytesIO(v))
    return b.getvalue()

def build():
    pkg,m=payload()
    data={'payload'+k:b for k,b in pkg.items()}
    arc=archive(data)
    m.update(sha256=sha(arc),package='x2v-'+V+'-package.tar')
    tools=installers(m)
    tools['revert.sh']=(HERE/'revert.sh').read_text()
    tools['rates.sh']=(HERE/'rates.sh').read_text()
    tools['manifest.json']=json.dumps(m,indent=2)+'\n'
    tools['tools.sha']=hashes({k:sha(s.encode()) for k,s in tools.items()})
    files={k:v.encode() for k,v in tools.items()}
    with tempfile.TemporaryDirectory() as td:
        ui=Path(td)
        for k,b in {**pkg,**files}.items():
            if k.endswith('.sh'):subprocess.run(['/bin/sh','-n'],input=b,check=True)
            if k.startswith(G+'/'):
                path=ui/k[len(G)+1:];path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b)
        for k in ui.rglob('*.qml'):
            subprocess.run([ROOT/'.venv/bin/pyside6-qmlformat',k],stdout=subprocess.DEVNULL,check=True)
        subprocess.run(['node',ROOT/'native-video/product/verify_keys.js',ui],check=True)
    tx=archive({**data,**files})
    OUT.mkdir(parents=True,exist_ok=True)
    delivery=dict(version=V,sha256=sha(tx),package=m['sha256'],members=len(pkg)+len(tools))
    outputs={**files,m['package']:arc,'transfer.tar':tx,'delivery.json':(json.dumps(delivery,indent=2)+'\n').encode()}
    if (B/'staged').exists():
        assert all((OUT/k).read_bytes()==v for k,v in outputs.items())
    else:
        for k,b in outputs.items():(OUT/k).write_bytes(b)
    print(delivery)
if __name__=='__main__':build()
