"""S rollback, unchanged W image stack. Idle AF notification throttling only."""
from pathlib import Path
import sys,json,hashlib,tarfile,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE.parent/'quiet'))
import build as q
sys.path.insert(0,str(HERE.parent.parent/'install-20261215q'))
import make as pkg
from make import one,sha,hashes
V='20261215y'
W='20261215w'
D='/blackbox/x2v-shutter-'+V
G='/blackbox/x2v-native-20261011/gui-tracking-'+V
F=D+'/x2v_vot_preference_daemon_20261113f_y.sh'
WAIT='/system/bin/x2v_pref_wait_20261215y'
OLD_HASH='2ae7cc3c2f7d152b72ffe0cafcf21df968e7e95b6939f39f7bf90c0e3abab910'
OUT=ROOT/'local-verification/recording-incident-20261215/y'
P=OUT.parent/'w/release'
M=pkg.read(P/'manifest.json')
def daemon():
    orig=ROOT/'local-verification/pref-quiet-read-20261113f/pref_daemon.sh'
    assert sha(orig.read_bytes())==OLD_HASH
    s=one(orig.read_text(),'owner=$1;last=', '''owner=$1;last=
idle_wait() {
    if [ "$LIVE" = /tmp/x2v-live ] && [ -x '''+WAIT+''' ]; then
        '''+WAIT+''' "$owner" "$X2V_PREF_GENERATION" "$1" && return 0
    fi
    sleep .1
}''')
    s=one(s,"    case \"$seq\" in ''|*[!0-9-]*) sleep .1;continue;; esac",'''    case "$seq" in
        '') if [ ! -e "$LIVE/vot-pref-request" ];then idle_wait "";else sleep .1;fi; continue;;
        *[!0-9-]*) sleep .1;continue;;
    esac''')
    return one(s,'    sleep .1\ndone','''    if [ -z "$extra" ] && [ "$seq" = "$last" ];then
        idle_wait "$last"
    else
        sleep .1
    fi
done''')
def path(v):return v.replace(W,V)
def payload():
    assert sha((P/M['package']).read_bytes())==M['sha256']=='000c93e65f1c37d74d6b9861331eebf9755413b3c0d9a09ebab7923b7ff15d8b'
    with tarfile.open(P/M['package']) as a:
        orig={p.name[7:]:a.extractfile(p).read() for p in a}
    assert {k:sha(b) for k,b in orig.items()}==M['files']
    files={}
    loader=path(M['loader'])
    for k,b in orig.items():
        if k in (M['boot'],M['stub']):continue
        if k.startswith('/system/lib64/libx2v_quality'):
            files[k]=b
            continue
        if k==M['loader']:b=one(b,G.replace(V,W).encode('utf-16le'),G.encode('utf-16le'))
        if k in (M['session'],M['supervisor']):
            b=b.replace(('x2v-shutter-'+W).encode(),D.split('/')[-1].encode()).replace(('gui-tracking-'+W).encode(),G.split('/')[-1].encode()).replace(M['loader'].encode(),loader.encode())
        files[path(k)]=b
    sup,session=path(M['supervisor']),path(M['session'])
    files[sup]=one(files[sup],M['files'][M['loader']].encode(),sha(files[loader]).encode())
    files[WAIT]=(OUT/'wait_pref').read_bytes()
    files[F]=daemon().encode()
    files[session]=one(files[session],b'PREF_DAEMON=/system/etc/x2v/x2v_vot_preference_daemon_20261113f.sh',('PREF_DAEMON='+F).encode())
    files[session]=one(files[session],OLD_HASH.encode(),sha(files[F]).encode())
    inherited={k:v for k,v in M['runtime'].items() if k not in M['files']}
    runtime={**inherited,**{k:sha(v) for k,v in files.items()}}
    boot,stub=map(path,(M['boot'],M['stub']))
    files[boot]=one(orig[M['boot']],M['stub'].encode(),stub.encode())
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+hashes(runtime)+
        'X2V_FILES\nthen\n    exec /system/bin/sh /system/etc/x2v/x2v_video_supervisor_20261215s.sh\nfi\nexec /system/bin/sh '+sup+'\n').encode()
    return files,dict(M,version=V,loader=loader,boot=boot,stub=stub,session=session,supervisor=sup,
        watch=path(M['watch']),files={k:sha(v) for k,v in files.items()},runtime=runtime)
def installers(m):
    a=path((P/'activate.sh').read_text())
    bins=sorted(k for k in m['files'] if k.startswith(('/system/bin/','/system/lib64/')))
    a=one(a,next(line for line in a.splitlines() if line.startswith('    for dst in /system/')),
        '    for dst in '+' '.join(bins)+';do')
    loops='for dst in "$D/af-watch.sh" "$D/session.sh"'
    assert a.count(loops)==2
    a=a.replace(loops,'for dst in "$D/'+Path(F).name+'" "$D/af-watch.sh" "$D/session.sh"')
    return {'activate.sh':a,'qa_release.sh':path((P/'qa_release.sh').read_text()),
            'launch.sh':path((P/'launch.sh').read_text()),'preflight.sh':(P/'preflight.sh').read_text(),
            'runtime.sha':hashes(m['runtime']),'payload.sha':hashes(m['files'],'payload')}
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    q.compile_wait(OUT/'wait_pref',False)
    pkg.payload=payload;pkg.installers=installers
    pkg.OUT=OUT/'release';pkg.B=OUT;pkg.V=V;pkg.G=G
    with tempfile.TemporaryDirectory() as td:
        pkg.HERE=Path(td)
        for name in ('revert.sh','rates.sh'):
            source=(P/name).read_text()
            text=path(source).replace('quality${rate}_'+V,'quality${rate}_'+W)
            (pkg.HERE/name).write_text(text)
        pkg.build()
if __name__=='__main__':main()
