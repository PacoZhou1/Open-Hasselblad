"""Offline transfer builder. Never touches a device. Exclude any diagnostic slot."""
import json,hashlib,tarfile,io,sys,subprocess
from pathlib import Path
from package_camera import DST,V,P,read,h
from verify_installed import validate
DIR=DST.parent/'installation'
def add(arc,name,body):
    a=tarfile.TarInfo(name)
    a.size=len(body)
    a.mode=0o755 if name.endswith('.sh') else 0o644
    arc.addfile(a,io.BytesIO(body))

def package():
    _,_,previous=read()
    m=json.loads((DST/'manifest.json').read_text())
    assert m['version']==V and m['requires']==m['fallback']==previous['version']==P
    inner=DST/m['package']
    assert h(inner.read_bytes())==m['sha256']
    files={n:(DST/n).read_bytes() for n in ('activate.sh','qa_release.sh','qa_rates.sh','runtime.sha','payload.sha','manifest.json')}
    with tarfile.open(inner) as t:
        assert len(t.getmembers())==len(m['files'])
        for f in t.getmembers():
            assert f.isfile() and f.name.startswith(('payload/blackbox/','payload/system/'))
            p=f.name[7:]
            assert '..' not in p and p in m['files'] and p not in previous['runtime']
            data=t.extractfile(f).read()
            assert h(data)==m['files'][p]
            assert b'X2V_BENCH_DR' not in data and b'G50_T(' not in data and b'quality.bin' not in data
            files[f.name]=data
    for key,pref,which in [('files','payload','payload.sha'),('runtime','','runtime.sha')]:
        assert files[which]==''.join(f'{s}  {pref}{n}\n' for n,s in sorted(m[key].items())).encode()
    # Runtime dependencies must be in this package or inherited byte-for-byte.
    assert all(m['files'].get(n,previous['runtime'].get(n))==s for n,s in m['runtime'].items())
    for n,s in m['runtime'].items():
        assert (s+'  '+n+'\n').encode() in files['payload'+m['stub']]
    assert previous['stub'].encode() in files['payload'+m['stub']]
    assert m['stub'].encode() in files['payload'+m['boot']]
    for name in ('activate.sh','qa_release.sh','qa_rates.sh'):
        subprocess.run(['sh','-n'],input=files[name],check=True)
    DIR.mkdir(exist_ok=True)
    target=DIR/'transfer.tar'
    with tarfile.open(target,'w',format=tarfile.USTAR_FORMAT) as arc:
        for n,b in files.items():add(arc,n,b)
    sha=h(target.read_bytes())
    (DIR/'delivery.json').write_text(json.dumps(dict(archive=sha,payload=m['sha256'],version=V,file_count=len(files)),indent=2))
    return sha

def authorize(evidence):
    """Produce acceptance receipts only for evidence from all three release binaries."""
    assert (DST/'device-staged').is_file()
    run=validate(DST,evidence)
    receipt=json.loads((DIR/'delivery.json').read_text())
    assert run['verified_files']==receipt['payload']
    assert (DST/'device-staged').read_text().strip()==receipt['archive']
    assert h((DIR/'transfer.tar').read_bytes())==receipt['archive']
    file=DIR/'results.tar'
    with tarfile.open(file,'w',format=tarfile.USTAR_FORMAT) as t:
        add(t,'acceptance.json',(evidence/'acceptance.json').read_bytes())
        for fps in (30,25,24):
            assert run['rates'][fps]['ok']
            add(t,'pass-'+str(fps),('PASS-%d\n'%fps).encode())
    return h(file.read_bytes())

if __name__=='__main__':
    if len(sys.argv)==1:print(package())
    elif len(sys.argv)==3 and sys.argv[1]=='accept':print(authorize(Path(sys.argv[2])))
    else:raise SystemExit('usage: delivery.py [accept QA-directory]')
