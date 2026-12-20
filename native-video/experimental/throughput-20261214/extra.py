"""Prepare a named module & selector for an existing 14h trial, offline."""
from pathlib import Path
import re,hashlib,json,sys,subprocess,tarfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/remaining-20261214'
H=ROOT/'local-verification/af-drive-20261214/20261214h'
D='/blackbox/x2v-qa-1214h30/trial'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def prepare(name,fps,source=None):
    assert re.fullmatch(r'[a-z][a-z0-9]{1,13}',name) and fps in (24,25,30)
    d=OUT/'trial'
    dest=d/(name+'-bundle')
    assert not (dest/'staged').exists()
    dest.mkdir(exist_ok=True)
    base=source if source else OUT/'cross'/str(fps)
    j=json.loads((base/'receipt.json').read_text())
    lib=base/f'quality{fps}.so'
    assert j['fps']==fps and j['sha256']==sha(lib) and j['elf_abi_match']
    data=lib.read_bytes()
    assert len(data)<550000 and b'/quality.bin' not in data
    m=json.loads((H/'manifest.json').read_text())
    original=f'/system/lib64/libx2v_quality{fps}_20261212b.so'
    path='/system/lib64/libx2v_qah30_'+name+'.so'
    assert path not in m['runtime']
    slot=(d/'module-slot.sh').read_text()
    for k,v in [('src',D+'/'+name+'.so'),('new',path),('hex',sha(lib))]:
        slot,count=re.subn('(?m)^'+k+'=.*$',k+'='+v,slot)
        assert count==1
    t=(H/'session.sh').read_text()
    assert m['runtime']['/blackbox/x2v-shutter-20261214h/session.sh']==sha(H/'session.sh')
    assert t.count(original)==t.count(m['runtime'][original])==1
    t=t.replace(original,path).replace(m['runtime'][original],sha(lib))
    for k,s in [('module-'+name+'.sh',slot),(name+'.sh',t)]:
        (dest/k).write_text(s)
        subprocess.run(['sh','-n',dest/k],check=True)
    (dest/(name+'.so')).write_bytes(data)
    members=[name+'.sh',name+'.so','module-'+name+'.sh']
    with tarfile.open(dest/'package.tar','w',format=tarfile.USTAR_FORMAT) as pack:
        for k in members:pack.add(dest/k,arcname=k)
    index=dict(name=name,fps=fps,path=path,sha=sha(lib),package=sha(dest/'package.tar'),
        files={k:sha(dest/k) for k in members})
    (dest/'plan.json').write_text(json.dumps(index,indent=2)+'\n')
    print(name,path,sha(lib)[:10])
if __name__=='__main__':
    for fps in (30,25,24):prepare('cross'+str(fps),fps)
