"""Timed editions sit on top of the measured P controls. Temporary trials only."""
from prepare_test import B,W,hashes,single,sha
from pathlib import Path
from io import BytesIO
import subprocess,tarfile,json,sys
def package(flavour):
    assert flavour in ('turnn','turno','turnq')
    sliced=flavour=='turnq'
    stamp='20261215v' if sliced else '20261215t'
    out=W/flavour
    out.mkdir(exist_ok=True)
    assert not (out/'staged').exists()
    base='/blackbox/x2v-shutter-20261214j/'
    dest=base+flavour
    ref=W/'usbp'
    trial=W/'turnl'
    for d in (ref,trial,W/'turni'):
        assert sha((d/'qa.tar').read_bytes())==(d/'staged').read_text().strip()
    files={}
    session=(trial/'session.sh').read_text()
    init=(W/'turni'/'qa_release.sh').read_text().replace(base+'turni',dest)
    init=init.replace(base+'usbl',base+'usbp').replace('libx2v_gui_motion_20261214l.so','libx2v_gui_motion_20261214p.so')
    init=single(init,'cd "$D"\nsha256sum','cd "$D"\nsha256sum -c '+base+'turnl/runtime.sha >/dev/null\nsha256sum')
    files['qa_release.sh']=init.encode()
    files['preflight.sh']=(ref/'preflight.sh').read_bytes()
    files['launch.sh']=(W/'turni'/'launch.sh').read_bytes().replace(b'turni',flavour.encode())
    sup=single((ref/'supervisor.sh').read_text(),base+'turnl/session.sh',dest+'/session.sh')
    files['supervisor.sh']=sup.encode()
    rt={}
    slot=Path(__file__).resolve().parents[1]/'transition-20261214/rates_slot.sh'
    s=slot.read_text().replace('@FOLDER@',dest).replace('_20261214e2.so','_'+stamp+'.so')
    for fps in (24,25):
        d=B/'transition'/('sliced' if sliced else 'timed')/str(fps)
        proof=json.loads((d/'receipt.json').read_text())
        k=f'quality{fps}.so'
        data=(d/k).read_bytes()
        assert sha(data)==proof['sha']
        prev=f'/system/lib64/libx2v_quality{fps}_20261214e2.so'
        new=prev.replace('20261214e2',stamp)
        session=single(single(session,prev,new),proof['parent'],proof['sha'])
        rt[new]=proof['sha']
        if flavour!='turno':files[k]=data
        s=single(s,f'@{fps}@',proof['sha'])
    if flavour!='turno':files['slot.sh']=s.encode()
    v='1' if flavour!='turnn' else '0'
    key='        export X2V_RESIDENT=$RESIDENT'
    session=single(session,key,key+'\n        case "$FPS" in 24|25) export X2V_PRR_PRIORITY_BOOST='+v+';; esac')
    files['session.sh']=session.encode()
    for k in ('session.sh','supervisor.sh'):
        rt[dest+'/'+k]=sha(files[k])
    files['runtime.sha']=hashes(rt).encode()
    files['tools.sha']=hashes({k:sha(v) for k,v in files.items()}).encode()
    with tarfile.open(out/'qa.tar','w',format=tarfile.USTAR_FORMAT) as tar:
        for n,b in files.items():
            (out/n).write_bytes(b)
            if n.endswith('.sh'):subprocess.run(['sh','-n',out/n],check=True)
            a=tarfile.TarInfo(n);a.size=len(b);a.mode=0o644
            tar.addfile(a,BytesIO(b))
    print(flavour,len(files),sha((out/'qa.tar').read_bytes())[:12])
if __name__=='__main__':
    for f in (sys.argv[1:] or ('turnn','turno')):package(f)
