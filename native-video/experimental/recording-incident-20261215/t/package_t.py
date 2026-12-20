"""Build T from installed S; publish selector last, restore S on withdrawal."""
from pathlib import Path
import sys,json,tarfile,tempfile
from receivers import OUT,ROOT,HERE
import importlib.util
spec=importlib.util.spec_from_file_location('pkg',HERE.parent.parent/'install-20261215q/make.py')
pkg=importlib.util.module_from_spec(spec);spec.loader.exec_module(pkg)
one,hashes,sha=pkg.one,pkg.hashes,pkg.sha
OLD='20261215s'
V='20261215t'
P=ROOT/'releases'/('x2v-'+OLD+'-controls')
M=pkg.read(P/'manifest.json')
R='/blackbox/x2v-shutter-'+V
G='/blackbox/x2v-native-20261011/gui-tracking-'+V
def fresh(s):return s.replace(OLD,V).replace('20261215q',OLD)
def payload():
    assert sha((P/M['package']).read_bytes())==M['sha256']=='3dc7554be628392d6f2153f8ff6b1a835d9fb5cfdcfce125d5c617a6e4f47a19'
    with tarfile.open(P/M['package']) as a:
        orig={n.name[7:]:a.extractfile(n).read() for n in a}
    assert {k:sha(v) for k,v in orig.items()}==M['files']
    loader=M['loader'].replace(OLD,V)
    files={k.replace(OLD,V):v for k,v in orig.items() if k.startswith('/blackbox/')}
    files[loader]=one(orig[M['loader']],G.replace(V,OLD).encode('utf-16le'),G.encode('utf-16le'))
    sup=R+'/supervisor.sh'
    files[sup]=one(files[sup].decode().replace(OLD,V),M['files'][M['loader']],sha(files[loader])).encode()
    sess=R+'/session.sh'
    text=files[sess].decode().replace(OLD,V)
    text=one(text, 'LD_PRELOAD=$1 exec "$2"', 'X2V_CAPTURE_OWNER=$$ X2V_SESSION_LIBS=$1 LD_PRELOAD=$1 exec "$2"')
    rec=pkg.read(OUT/'receivers.json')
    assert sha((HERE/'owner.h').read_bytes())==rec['owner']
    inherited={k:v for k,v in M['runtime'].items() if k.startswith('/system/') and k!=M['loader']}
    for fps in (24,25,30):
        k=f'/system/lib64/libx2v_quality{fps}_20261215q.so'
        new=k.replace('20261215q',V)
        val=rec['rates'][str(fps)]
        oldsha=inherited.pop(k)
        assert oldsha==val['parent']
        lib=(OUT/f'quality{fps}.so').read_bytes()
        assert sha(lib)==val['product']
        files[new]=lib
        text=one(one(text,k,new),oldsha,sha(lib))
    files[sess]=text.encode()
    assert len(inherited)==3
    runtime={**inherited,**{k:sha(v) for k,v in files.items()}}
    boot=fresh(M['boot']);stub=fresh(M['stub'])
    files[boot]=one(orig[M['boot']],M['stub'].encode(),stub.encode())
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(runtime)+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+M['stub']+'\nfi\nexec /system/bin/sh '+sup+'\n').encode()
    assert not set(files)&set(M['runtime'])
    return files,dict(version=V,requires=OLD,fallback=OLD,parent_sha=M['sha256'],loader=loader,
        boot=boot,stub=stub,player=M['player'],session=sess,supervisor=sup,watch=R+'/af-watch.sh',
        files={k:sha(v) for k,v in files.items()},runtime=runtime,rates=M['rates'],firmware=M['firmware'],
        private_map_included=False)
def installers(m):
    a=fresh((P/'activate.sh').read_text()).replace('Requires 13b','Requires 15s')
    libs=sorted(k for k in m['files'] if k.startswith('/system/lib64/'))
    assert len(libs)==4
    a=one(a,'    for dst in '+m['loader']+';do','    for dst in '+' '.join(libs)+';do')
    qa=fresh((P/'qa_release.sh').read_text())
    assert 'x2v_product_boot_20261215s.sh' in qa and '/x2v-shutter-20261215s/runtime.sha' in qa
    return {'activate.sh':a,'qa_release.sh':qa,'launch.sh':fresh((P/'launch.sh').read_text()),
            'preflight.sh':(P/'preflight.sh').read_text(),'runtime.sha':hashes(m['runtime']),
            'payload.sha':hashes(m['files'],'payload')}
def main():
    pkg.payload=payload;pkg.installers=installers
    pkg.OUT=OUT/'release';pkg.B=OUT
    pkg.V=V;pkg.G=G
    with tempfile.TemporaryDirectory() as tmp:
        pkg.HERE=Path(tmp)
        (pkg.HERE/'revert.sh').write_text(fresh((P/'revert.sh').read_text()).replace('15q_selected','15s_selected').replace('reload 15q','reload 15s'))
        rates=(P/'rates.sh').read_text().replace(OLD,V).replace('20261215q',V)
        rates=one(rates,'    log "up $rate"',r'''    log "up $rate"
    mysource=$(get source_pid)
    grep -Fq "X2V_CAPTURE owner=$mysource isolated=1" "$b/video/service.log" || exit 44''')
        (pkg.HERE/'rates.sh').write_text(rates)
        pkg.build()
if __name__=='__main__':main()
