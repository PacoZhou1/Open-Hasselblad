"""Read 4x90 real MOV frames. Inject matching Bayer at the decoder boundary."""
import ast,json,os,shutil,struct,subprocess,tempfile,hashlib,time,types
from pathlib import Path
import numpy as np
from fixtures import ROOT, LOCAL, OLD, OUT, SOURCE, PAIR, sha
from guard import one
import hdr_compact as compact
from PySide6.QtGui import QImage

SOURCE_FILES=PAIR/'reclaim/src'
SOURCE_HASH=json.loads((PAIR/'reclaim/receipt.json').read_text())['sources']
ARCHIVE=json.loads((PAIR/'pressure.json').read_text())
NAMES=('174240','172827','144643','145619')
RGB=486*364*3


def pure(file,names,context):
    # The earlier builders assign their own output tree at import. Evaluate
    # their pure fixture functions only, substituting this run's own paths.
    tree=ast.parse(file.read_text())
    tree.body=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name in names]
    assert {f.name for f in tree.body}==set(names)
    ns={**globals(),**context}
    exec(compile(tree,str(file),'exec'),ns)
    return types.SimpleNamespace(**{name:ns[name] for name in names})


SOURCES=OLD/'afternoon'
DEC=LOCAL/'false-colour-20261110/decoder/ffmpeg'
frames=pure(SOURCE/'pressure.py',('sequence','sample'),dict(
    W=3888,H=2912,pb=types.SimpleNamespace(DEC=DEC)))


def build(folder):
    assert all(sha((SOURCE_FILES/name).read_bytes())==sig for name,sig in SOURCE_HASH.items())
    assert ARCHIVE['impl']==SOURCE_HASH['prr_view.c']
    stage=folder/'src'
    shutil.copytree(SOURCE_FILES,stage)
    for name in compact.PINS:
        f=stage/name
        b=f.read_bytes()
        assert compact.build(name,b)==b
        f.write_bytes(compact.build(name,b,trial=True))
    proc=pure(SOURCE/'test_native.py',('build',),dict(HERE=SOURCE,STAGE=stage))
    proc.build(folder,'address,undefined')
    return {name:sha((stage/name).read_bytes()) for name in compact.PINS}


def verify_rgb(path,digest,mono=False):
    b=path.read_bytes()
    header=b'P5\n486 364\n255\n' if mono else b'P6\n486 364\n255\n'
    assert b.startswith(header) and len(b)==len(header)+(RGB//3 if mono else RGB)
    data=b[len(header):]
    if mono:
        image=QImage(str(path))
        assert not image.isNull() and image.width()==486 and image.height()==364
        assert image.format()==QImage.Format.Format_Grayscale8
        rgb=image.convertToFormat(QImage.Format.Format_RGB888)
        # QImage aligns scanlines; ignore only the per-line tail padding.
        data=np.frombuffer(rgb.constBits(),'u1').reshape(364,rgb.bytesPerLine())[:,:486*3].tobytes()
    assert sha(data)==digest,(path.name,sha(data),digest)
    return len(b)


def footage(folder,name,*,keep=None):
    work=folder/name
    work.mkdir()
    clip=work/('X2V_PRR_20261216_'+name+'.mov')
    clip.symlink_to(SOURCES/name/'fullspeed.mov')
    play=work/'play'
    play.mkdir()
    motion=work/'motion'
    still=work/'still'
    sites=np.array(sorted(set(json.loads((LOCAL/'shutter-20261213/private/col-projected.json').read_text())[0])),'<u4')
    assert len(sites)==5091
    refs=[r for r in ARCHIVE['frames'] if r['clip']==name]
    planes=repairs=written=0
    records=[]
    with subprocess.Popen([folder/'probe',clip.name,'delay'],cwd=work,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            proc.stdin.write(sites.tobytes())
            for k,index,raw,params in frames.sequence(name):
                assert refs[k]['index']==index and refs[k]['seq']==k
                proc.stdin.write(params.tobytes())
                proc.stdin.write(memoryview(raw).cast('B'))
                proc.stdin.flush()
                line=proc.stdout.readline().decode().split()
                assert line[:3]==['frame',str(k),str(k+1)],line
                lines=(play/'serial').read_text().splitlines()
                assert lines[:2]==[str(k+1),clip.name]
                rgb=play/f'bank{(k+1)%4}.ppm'
                if k==89:
                    assert len(lines)==2 and line[4]=='0'
                    assert rgb.read_bytes().startswith(b'P6\n972 728\n255\n')
                else:
                    ref=refs[k]
                    assert lines[2]==f'M1 {k+1} {k}' and line[4]=='1'
                    assert int(line[3])==ref['repairs']
                    repairs+=int(line[3])
                    verify_rgb(rgb,ref['sdr'])
                    for tag in ('base','gain'):
                        path=motion/f'{tag}-{k+1}.ppm'
                        written+=verify_rgb(path,ref[tag],tag=='gain')
                        if keep:
                            os.link(path,keep/f'{name}-{tag}-{k+1}.ppm')
                    if keep:
                        os.link(rgb,keep/f'{name}-sdr-{k+1}.ppm')
                    planes+=1
                    records.append([index,ref['sdr'],ref['base'],ref['gain']])
                    # One pending + one front, with exactly one cycle of delay.
                    (motion/'ack').write_text(f'M1 {k+1} {k+1} {k} 0\n')
                proc.stdin.write(b'x');proc.stdin.flush()
            line=proc.stdout.readline().decode().split()
            assert line[0]=='end' and int(line[1])>planes
            proc.stdin.write(b'x');proc.stdin.flush()
            assert proc.wait(timeout=15)==0 and not motion.exists() and not still.exists()
        finally:
            if proc.poll() is None: proc.kill()
    assert planes==89
    return dict(name=name,mov=sha(clip.read_bytes()),first=refs[0]['index'],last=refs[-1]['index'],
        frame_digests=sha(json.dumps(records).encode()),decoded=90,motion=planes,repairs=repairs,
        c9_pair_bytes=(RGB+15)*2*planes,trial_pair_bytes=written,
        static_tail=1,pixel_differences=0,clean_exit=True)


def run():
    with tempfile.TemporaryDirectory(dir=OUT) as t:
        d=Path(t)
        result=dict(scope='Clang ASan/UBSan on host. Real checked MOV, Bayer injected. Forced due, simulated one-cycle ack. QImage RGB parity versus archived C9-compatible pressure references. No device FPS.',pins=compact.PINS,outputs=build(d),clips=[])
        for name in NAMES:
            row=footage(d,name)
            print(row,flush=True)
            result['clips'].append(row)
        (OUT/'compact.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    run()

