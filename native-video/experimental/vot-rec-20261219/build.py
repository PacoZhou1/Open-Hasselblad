"""A7-dependent GUI update. Keep all recording, playback and calibration files."""
import hashlib, json, io, tarfile, subprocess
from pathlib import Path
from patch import HERE, TRANSFORMS, one

ROOT=HERE.parents[2]
PREV=ROOT/'releases/x2v-20261217a7-field'
OUT=ROOT/'local-verification/vot-rec-20261219/release'
BASE='20261217a7'
V='20261219a1'
MK=ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
def sha(data):return hashlib.sha256(data).hexdigest()
def sums(entries):return ''.join(h+'  '+p+'\n' for p,h in sorted(entries.items()))
def renamed(x):return x.replace(BASE,V)

def build():
    old=json.loads((PREV/'manifest.json').read_text())
    arc=PREV/old['package']
    assert old['version']==BASE and old['sha256']==sha(arc.read_bytes())=='4758d098a513f2bd17e0a36bc1b8d03a4481d5761bf48fe314591f63df26b938'
    with tarfile.open(arc)as t:
        a={m.name.removeprefix('payload'):t.extractfile(m).read()for m in t if m.isfile()}
    assert {p:sha(z)for p,z in a.items()}==old['files']
    paths={k:renamed(old[k])for k in ('loader','supervisor','boot','stub')}
    g=next(p.rsplit('/',1)[0] for p in a if p.endswith('/main.qml'))
    assert len(g)==len(renamed(g))
    new={renamed(p):b for p,b in a.items() if p.startswith(g+'/')}
    for f,fn in TRANSFORMS.items():
        p=renamed(g)+'/'+f
        new[p]=fn(new[p].decode()).encode()
    lib=one(a[old['loader']],g.encode('utf-16le'),renamed(g).encode('utf-16le'))
    new[paths['loader']]=lib
    sup=one(a[old['supervisor']].decode(),g,renamed(g))
    sup=one(sup,old['loader'],paths['loader'])
    new[paths['supervisor']]=one(sup,sha(a[old['loader']]),sha(lib)).encode()
    # The original slot and all script dependencies stay present for rollback.
    run={k:h for k,h in old['runtime'].items() if k not in (old['loader'],old['supervisor']) and not k.startswith(g+'/')}
    run.update({p:sha(b) for p,b in new.items()})
    boot=a[old['boot']].decode().replace(BASE,V).replace(old['fallback'],BASE)
    assert boot.count(old['boot'])==2 and paths['stub'] in boot
    new[paths['boot']]=boot.encode()
    stub=a[old['stub']].decode().split("<<'X2V_FILES'\n")[0]+"<<'X2V_FILES'\n"+sums(run)
    stub+='X2V_FILES\nthen\n    exec /system/bin/sh '+old['boot']+'\nfi\nexec /system/bin/sh '+paths['supervisor']+'\n'
    new[paths['stub']]=stub.encode()
    for p,b in new.items():
        if p.endswith('.sh'):subprocess.run([MK,'-n'],input=b,check=True)
    assert all(run[k]==h for k,h in old['runtime'].items() if 'libx2v_quality' in k)
    package='x2v-'+V+'-package.tar'
    m=dict(old,**paths,version=V,requires=BASE,fallback=BASE,package=package,
           parent_sha=old['sha256'],runtime=run,files={p:sha(b)for p,b in new.items()})
    m.pop('trial_sha',None)
    m['extra'].update(predecessor_sha=old['sha256'],change='bounded-vot-publisher-gap',gui_delta=True)
    OUT.mkdir(exist_ok=True,parents=True)
    with tarfile.open(OUT/package,'w',format=tarfile.USTAR_FORMAT)as t:
        for p,b in sorted(new.items()):
            e=tarfile.TarInfo('payload'+p);e.mode=0o755 if p.endswith(('.sh','.so')) else 0o644
            e.size=len(b);t.addfile(e,io.BytesIO(b))
    m['sha256']=sha((OUT/package).read_bytes())
    (OUT/'runtime.sha').write_text(sums(run))
    (OUT/'payload.sha').write_text(sums({'payload'+p:h for p,h in m['files'].items()}))
    (OUT/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
    print(m['version'],m['sha256'],len(new))
if __name__=='__main__':build()
