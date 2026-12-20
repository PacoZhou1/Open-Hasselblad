"""Create the field payload from the verified Z6 branch and the staged quality objects."""
import json,tarfile,sys,tempfile
from ui_stage import Path,HERE,M,P,ROOT,WORK
import wire
sys.path.insert(0,str(HERE.parent/'install-20261215q'))
import make as pkg
from make import sha,hashes,one,read
V='20261215z8'
BASE=M['version']
assert BASE=='20261215z6'
OUT=WORK.parent/V
D='/blackbox/x2v-shutter-'+V
G0='/blackbox/x2v-native-20261011/gui-startup-'+BASE
G=G0.replace(BASE,V)
CLI=read(WORK/'native6/location.json')
BOOT=HERE.parent/'boot-20261215'
P7=WORK.parent/'20261215z7/release'
def fresh(s):return s.replace(BASE,V).replace('_20261215w.so','_'+V+'.so')
def payload():
    assert sha((P/M['package']).read_bytes())==M['sha256']
    with tarfile.open(P/M['package']) as t: orig={k.name[7:]:t.extractfile(k).read()for k in t}
    assert {k:sha(v)for k,v in orig.items()}==M['files']
    files={}
    nodes={}
    for r in ('24','25','30'):
        f=WORK.parent/'daily/progressive'/r
        data=(f/('quality'+r+'.so')).read_bytes()
        proof=read(f/'evidence.json')
        path='/system/lib64/libx2v_quality'+r+'_20261215w.so'
        assert sha(data)==proof['product'] and M['files'][path]==proof['parent_z6']
        assert proof['lower_shadow_only'] and proof['progressive']
        nodes[path]=data
    for k,data in orig.items():
        if k in (M['stub'],M['boot']):continue
        if k==M['loader']:
            data=one(data,G0.encode('utf-16le'),G.encode('utf-16le'))
        elif k in nodes:data=nodes[k]
        elif k==M['session']:
            x=fresh(data.decode())
            for lib,quality in nodes.items():
                x=one(x,M['files'][lib],sha(quality))
            data=x.encode()
        elif k==M['supervisor']:
            data=wire.controller(fresh(data.decode()),D).encode()
        elif k==G0+'/main.qml':data=wire.ui(data.decode()).encode()
        elif k==G0+'/ExperimentalVideoUi.qml':data=wire.menu(data.decode()).encode()
        elif k==G0+'/ExperimentalVideoSettings.qml':data=wire.settings(data.decode()).encode()
        files[fresh(k)]=data
    sup=fresh(M['supervisor']);loader=fresh(M['loader'])
    files[sup]=one(files[sup].decode(),M['files'][M['loader']],sha(files[loader])).encode()
    files[CLI['dest']]=(WORK/'native6/auto6-aarch64').read_bytes()
    assert sha(files[CLI['dest']])==CLI['sha']
    assert CLI['dest']=='/system/bin/x2v_auto6_20261215'+CLI['sha'][:8]
    files[D+'/six-session.sh']=(HERE/'six-session.sh').read_bytes()
    files[D+'/six-job.sh']=(HERE/'six-job.sh').read_text().replace('@DIR@',D).replace('@MERGER@',CLI['dest']).encode()
    assert all(k.startswith(G+'/') or not k.endswith('.qml') for k in files)
    inherited={k:v for k,v in M['runtime'].items()if k not in M['files']}
    run={**inherited,**{k:sha(v)for k,v in files.items()}}
    boot,stub=map(fresh,(M['boot'],M['stub']))
    files[boot]=(BOOT/'boot.sh').read_text().replace('@FALLBACK@',M['boot']).replace('@ROOT@',D).replace('@STUB@',stub).encode()
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(run)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+M['boot']+'\nfi\nexec /system/bin/sh '+sup+'\n').encode()
    return files,dict(M,version=V,requires=BASE,fallback=BASE,parent_sha=M['sha256'],
          trial_sha=None,loader=loader,boot=boot,stub=stub,session=fresh(M['session']),supervisor=sup,
          watch=fresh(M['watch']),files={k:sha(v)for k,v in files.items()},runtime=run,
          extra={'auto6':CLI,'quality':'progressive','sensor50':False})

def helper(name):
    raw=(P7/name).read_bytes()
    assert sha(raw)+'  '+name in (P7/'tools.sha').read_text().splitlines()
    return raw.decode().replace('20261215z7',V).replace('_20261215w.so','_'+V+'.so')
def installers(m):
    a=helper('activate.sh')
    a=one(a,'    for dst in /system/bin/', '    for dst in '+CLI['dest']+' /system/bin/')
    assert a.count('"$D/session.sh"')==2
    a=a.replace('"$D/session.sh"', '"$D/six-session.sh" "$D/six-job.sh" "$D/session.sh"')
    return {'activate.sh':a,'qa_release.sh':helper('qa_release.sh'),'launch.sh':helper('launch.sh'),
            'preflight.sh':helper('preflight.sh'),'runtime.sha':hashes(m['runtime']),'payload.sha':hashes(m['files'],'payload')}
def main():
    pkg.payload=payload;pkg.installers=installers
    pkg.OUT=OUT/'release';pkg.B=OUT;pkg.V=V;pkg.G=G
    with tempfile.TemporaryDirectory()as d:
        pkg.HERE=Path(d)
        for name in ('revert.sh','rates.sh'):
            (pkg.HERE/name).write_text(helper(name))
        pkg.build()
if __name__=='__main__':main()
