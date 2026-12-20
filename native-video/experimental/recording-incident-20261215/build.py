"""Single Q follow-on; reuse all tested encoding modules and helper binaries."""
from logic import *
import make as pkg
import io
V='20261215r'
OLD='20261215q'
R='/blackbox/x2v-shutter-'+V
G='/blackbox/x2v-native-20261011/gui-tracking-'+V
D=ROOT/'local-verification/recording-incident-20261215'
def shift(t):
    return t.replace(OLD,V).replace('20261214h',OLD)
def payload():
    m,original=source()
    items=parts()
    files={}
    for k,b in original.items():
        if not k.startswith('/blackbox/'):continue
        fn=Path(k).name
        data=items.get(fn)
        if data is None and fn=='session.sh':data=b.decode()
        if data is not None:
            b=data.replace('/blackbox/x2v-shutter-'+OLD,R).replace('gui-tracking-'+OLD,'gui-tracking-'+V).encode()
        files[shift(k)]=b
    loader=shift(m['loader'])
    files[loader]=one(original[m['loader']],G.replace(V,OLD).encode('utf-16le'),G.encode('utf-16le'))
    s=files[R+'/supervisor.sh']
    s=one(s,m['loader'].encode(),loader.encode())
    s=one(s,m['files'][m['loader']].encode(),sha(files[loader]).encode())
    files[R+'/supervisor.sh']=s
    inherited={k:v for k,v in m['runtime'].items() if k.startswith('/system/') and k!=m['loader']}
    assert len(inherited)==6 and len(files)==46
    runtime={**inherited,**{k:sha(b) for k,b in files.items()}}
    boot=shift(m['boot']);stub=shift(m['stub'])
    files[boot]=one(original[m['boot']],m['stub'].encode(),stub.encode())
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+pkg.hashes(runtime)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+m['stub']+'\nfi\nexec /system/bin/sh '+R+'/supervisor.sh\n').encode()
    assert not set(files)&set(m['runtime'])
    return files,dict(version=V,requires=OLD,fallback=OLD,parent_sha=m['sha256'],loader=loader,
        boot=boot,stub=stub,player=m['player'],session=R+'/session.sh',supervisor=R+'/supervisor.sh',
        watch=R+'/af-watch.sh',files={k:sha(v) for k,v in files.items()},runtime=runtime,
        rates=m['rates'],firmware=m['firmware'],private_map_included=False)
def installers(m):
    a=shift((Q/'activate.sh').read_text())
    a=one(a,next(k for k in a.splitlines() if k.startswith('    for dst in /system/')),
          '    for dst in '+m['loader']+';do')
    qa=shift((Q/'qa_release.sh').read_text())
    assert 'x2v_product_boot_20261215q.sh' in qa and '/x2v-shutter-20261215q/runtime.sha' in qa
    return {'activate.sh':a,'qa_release.sh':qa,'launch.sh':shift((Q/'launch.sh').read_text()),
            'preflight.sh':(Q/'preflight.sh').read_text(),'runtime.sha':pkg.hashes(m['runtime']),
            'payload.sha':pkg.hashes(m['files'],'payload')}
def main():
    pkg.payload=payload;pkg.installers=installers
    pkg.OUT=D/'release';pkg.B=D
    pkg.V=V;pkg.HERE=N;pkg.G=G
    pkg.build()
if __name__=='__main__':main()
