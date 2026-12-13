"""Assemble the verified overlay over all files of 12a, never over a trial GUI."""
from pathlib import Path
import hashlib,io,json,subprocess,sys,tarfile

ROOT=Path(__file__).resolve().parents[3]
A='20261212a'
B='20261212b'
OLD=ROOT/f'releases/x2v-{A}-input'
DST=ROOT/f'releases/x2v-{B}-quality'
RUN=f'/blackbox/x2v-input-release-{B}'
GUI=f'/blackbox/x2v-native-20261011/gui-tracking-{B}'
PLAYER=f'/system/bin/x2v_prr_play_{B}'
def sha(b):return hashlib.sha256(b).hexdigest()
def once(t,a,b):
    if t.count(a)!=1:raise ValueError(a)
    return t.replace(a,b,1)

def package(build):
    old=json.loads((OLD/'manifest.json').read_text())
    idx=json.loads((build/'overlay.json').read_text())
    assert idx['base']==A and old['version']==A
    data={}
    with tarfile.open(OLD/f'x2v-{A}-package.tar') as arc:
        for name,h in old['files'].items():
            b=arc.extractfile('payload'+name).read()
            assert sha(b)==h
            data[name.replace(A,B)]=b
    files={f:(build/'overlay'/f).read_bytes() for f in idx['files']}
    assert {f:sha(v) for f,v in files.items()}==idx['files']
    loader=old['loader'].replace(A,B)
    oldloader=data[loader]
    src,dest=(('gui-tracking-'+v).encode('utf-16le') for v in (A,B))
    data[loader]=once(oldloader,src,dest)
    assert once(data[loader],dest,src)==oldloader
    data[GUI+'/PrrFrameSurface.qml']=files['PrrFrameSurface.qml']
    data[PLAYER]=files['x2v_prr_play']
    sup=files['supervisor.sh'].decode().replace(A,B)
    sup=once(sup,sha(oldloader),sha(data[loader]))
    sup=once(sup,'/data/local/tmp/x2v-quality/session.sh',RUN+'/session.sh')
    sup=once(sup,'/data/local/tmp/x2v-quality/x2v_prr_play',PLAYER)
    # Never spin if a different process currently owns the playback port.
    sup=once(sup,'PLAY_ID=""\nensure_play()', 'PLAY_ID=""\nPLAY_NEXT=0\nensure_play()')
    sup=once(sup,'    "$PLAY" --listen','    now; [ "$NOW" -ge "$PLAY_NEXT" ] || return 0\n    PLAY_NEXT=$((NOW+4))\n    "$PLAY" --listen')
    sess=files['session.sh'].decode().replace(A,B)
    for rate in (24,25,30):
        n=f'libx2v_quality{rate}.so'
        lib=f'/system/lib64/libx2v_quality{rate}_{B}.so'
        data[lib]=files[n]
        sess=once(sess,'/data/local/tmp/x2v-quality/'+n,lib)
        assert 'LIB_SHA='+sha(data[lib]) in sess
    assert '/data/local/tmp/x2v-quality' not in sess+sup
    data[RUN+'/session.sh']=sess.encode()
    data[RUN+'/supervisor.sh']=sup.encode()
    boot=old['boot'].replace(A,B)
    bootdata=once(data.pop(boot),A.encode(),B.encode())
    stub=f'/system/etc/x2v/x2v_video_supervisor_{B}.sh'
    data.pop(stub)
    check=''.join(f'{sha(b)}  {p}\n' for p,b in sorted(data.items()))
    data[stub]=('''#!/system/bin/sh
if ! sha256sum -c - >/dev/null 2>&1 <<'X2V_FILES'
'''+check+'''X2V_FILES
then
    exec /system/bin/sh /system/etc/x2v/x2v_video_supervisor_20261212a.sh
fi
exec /system/bin/sh '''+RUN+'/supervisor.sh\n').encode()
    data[boot]=bootdata
    DST.mkdir(exist_ok=True)
    archive=DST/f'x2v-{B}-package.tar'
    with tarfile.open(archive,'w',format=tarfile.USTAR_FORMAT) as arc:
        for name,b in sorted(data.items()):
            if name.endswith('.sh'):subprocess.run(['sh','-n'],input=b,check=True)
            i=tarfile.TarInfo('payload'+name)
            i.size=len(b)
            i.mode=0o755 if name.endswith('.sh') or name==PLAYER else 0o644
            arc.addfile(i,io.BytesIO(b))
    hashes={p:sha(b) for p,b in sorted(data.items())}
    (DST/'manifest.json').write_text(json.dumps(dict(version=B,requires=A,files=hashes,boot=boot,
        supervisor=RUN+'/supervisor.sh',loader=loader,player=PLAYER,fallback=old['boot']),indent=2)+'\n')
    (DST/'payload.sha').write_text(''.join(f'{h}  payload{p}\n' for p,h in hashes.items()))
    print(B,len(data),sha(archive.read_bytes()))

if __name__=='__main__':package(Path(sys.argv[1]))
