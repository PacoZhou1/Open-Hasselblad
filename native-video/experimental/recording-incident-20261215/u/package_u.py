"""Create an uninstalled candidate. Keep T's exact owner-aware image libraries.
S is last permanently published; the unpublished T scripts are not dependencies."""
from progress import HERE,one,adapt
from pathlib import Path
import sys,tempfile,tarfile,json
sys.path.insert(0,str(HERE.parent/'t'))
import package_t as t
from package_t import hashes,sha,pkg
V='20261215u'
T='20261215t'
OLD=t.OLD
G=t.G.replace(T,V)
OUT=t.OUT.parent/'u'
def fresh(text):return text.replace(T,V)
def source():
    src=t.OUT/'release'
    m=pkg.read(src/'manifest.json')
    assert sha((src/m['package']).read_bytes())==m['sha256']=='e5cccaefbf2d9ce5f4f2b851558bf78a40ef2c0088f880abb1574ddd47b2ac57'
    with tarfile.open(src/m['package']) as a:
        orig={n.name[7:]:a.extractfile(n).read() for n in a}
    assert {k:sha(v) for k,v in orig.items()}==m['files']
    return m,orig
def payload():
    m,orig=source()
    files={}
    for path,b in orig.items():
        if path in (m['stub'],m['boot']):continue
        if path==m['loader']:b=one(b,t.G.encode('utf-16le'),G.encode('utf-16le'))
        if path.startswith('/system/lib64/libx2v_quality'):
            files[path]=b
            continue
        data=adapt(Path(path).name,b)
        if path in (m['session'],m['supervisor']):
            data=fresh(data.decode()).replace('quality24_'+V,'quality24_'+T).replace('quality25_'+V,'quality25_'+T).replace('quality30_'+V,'quality30_'+T).encode()
        files[fresh(path)]=data
    sup=fresh(m['supervisor']); loader=fresh(m['loader'])
    files[sup]=one(files[sup],m['files'][m['loader']].encode(),sha(files[loader]).encode())
    inherited={k:v for k,v in m['runtime'].items() if k not in m['files']}
    runtime={**inherited,**{k:sha(v) for k,v in files.items()}}
    boot,stub=map(fresh,(m['boot'],m['stub']))
    files[boot]=one(orig[m['boot']],m['stub'].encode(),stub.encode())
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(runtime)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+t.M['stub']+'\nfi\nexec /system/bin/sh '+sup+'\n').encode()
    return files,dict(m,version=V,loader=loader,boot=boot,stub=stub,session=fresh(m['session']),
         supervisor=sup,watch=fresh(m['watch']),files={k:sha(v) for k,v in files.items()},runtime=runtime)
def installers(m):
    src=t.OUT/'release'
    a=(src/'activate.sh').read_text()
    a=one(fresh(a),next(k for k in fresh(a).splitlines() if k.startswith('    for dst in /system/')),
        next(k for k in a.splitlines() if k.startswith('    for dst in /system/')).replace(t.M['loader'].replace(OLD,T),m['loader']))
    for k in m['files']:
        if k.startswith('/system/lib64/'):assert k in a
    return {'activate.sh':a,'qa_release.sh':fresh((src/'qa_release.sh').read_text()),
            'launch.sh':fresh((src/'launch.sh').read_text()),'preflight.sh':(src/'preflight.sh').read_text(),
            'runtime.sha':hashes(m['runtime']),'payload.sha':hashes(m['files'],'payload')}
def main():
    pkg.payload=payload;pkg.installers=installers
    pkg.OUT=OUT/'release';pkg.B=OUT;pkg.V=V;pkg.G=G
    with tempfile.TemporaryDirectory() as td:
        pkg.HERE=Path(td)
        for name in ('revert.sh','rates.sh'):
            source=(t.OUT/'release'/name).read_text()
            text=fresh(source).replace('quality${rate}_'+V,'quality${rate}_'+T)
            (pkg.HERE/name).write_text(text)
        pkg.build()
if __name__=='__main__':main()
