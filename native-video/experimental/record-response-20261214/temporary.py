"""Prepare a reversible live comparison. Retain the installed startup and all /system files."""
import io
import subprocess
from candidate import OLD, NEW, OUT, GUI, D, RELEASE, ROOT, read, build, sha, json, tarfile, one

SLOT='20261214g'
STORED=ROOT/'local-verification/af-drive-20261214'/SLOT
WORK=OUT/'comparison'
dest=D+NEW
g=GUI+SLOT


def make():
    if (OUT/'device-staged').exists():raise ValueError('sealed')
    WORK.mkdir(exist_ok=True)
    m,files=build()
    old=json.loads((STORED/'manifest.json').read_text())
    loader=old['loader']
    assert old['version']==SLOT and loader.endswith(SLOT+'.so')
    a=files.pop(m['loader'].replace(OLD,NEW))
    assert sha(one(a,NEW.encode('utf-16le'),SLOT.encode('utf-16le'))) == old['runtime'][loader]
    assert sha(read()[1][m['loader']])==m['runtime'][m['loader']]
    files={k.replace(GUI+NEW,g):v for k,v in files.items()}
    path=dest+'/supervisor.sh'
    s=files[path].decode()
    s=one(s,GUI.split('/')[-1]+NEW,GUI.split('/')[-1]+SLOT)
    s=one(s,m['loader'].replace(OLD,NEW),loader)
    files[path]=one(s,sha(a),old['runtime'][loader]).encode()
    rt={k:v for k,v in m['runtime'].items() if k not in m['files']}
    rt[loader]=old['runtime'][loader]
    rt.update({k:sha(v) for k,v in files.items()})
    assert {k for k in rt if k.startswith(g+'/')}=={k for k in old['runtime'] if k.startswith(g+'/')}
    def checks(x):return ''.join(v+'  '+k+'\n' for k,v in sorted(x.items())).encode()
    def replace_versions(txt):
        return txt.replace(OLD,NEW).replace('20261213b',OLD)
    launch=replace_versions((RELEASE/'launch.sh').read_text())
    qa=replace_versions((RELEASE/'qa_release.sh').read_text())
    qa=one(qa,m['loader'].replace(OLD,NEW),loader)
    tools={'runtime.sha':checks(rt),'slot.sha':checks(old['runtime']),
           'parent.sha':checks(m['runtime']),
           'launch.sh':launch.encode(),'qa_release.sh':qa.encode(),
           'preflight.sh':(RELEASE/'preflight.sh').read_bytes()}
    tools['tools.sha']=checks({k:sha(v) for k,v in tools.items()})
    pkg=WORK/'trial.tar'
    trial={k.removeprefix(dest+'/') if k.startswith(dest+'/') else 'view/'+k.removeprefix(g+'/'):v for k,v in files.items()}
    assert all(k.startswith((dest+'/',g+'/')) for k in files)
    trial.update(tools)
    trial['staged.sha']=checks({k:sha(v) for k,v in trial.items()})
    with tarfile.open(pkg,'w',format=tarfile.USTAR_FORMAT) as a:
        for k,v in sorted(trial.items()):
            assert not k.startswith('/') and '..' not in k
            if k.endswith('.sh'):
                subprocess.run(['sh','-n'],input=v,check=True)
                assert b'mount -o' not in v and b'/system/etc/x2v/x2v_product_boot_20261214i' not in v
            info=tarfile.TarInfo(k)
            info.mode=0o755 if k.endswith('.sh') else 0o644
            info.size=len(v)
            a.addfile(info,io.BytesIO(v))
    (WORK/'receipt.json').write_text(json.dumps(dict(parent=OLD,slot=SLOT,trial=NEW,
        persistent=False,archive_sha256=sha(pkg.read_bytes()),runtime=rt),indent=2)+'\n')
    print('Temporary trial only:',pkg.name,len(trial),sha(pkg.read_bytes())[:12])

if __name__=='__main__':make()
