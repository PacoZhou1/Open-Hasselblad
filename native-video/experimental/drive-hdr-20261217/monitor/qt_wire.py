"""Connect the native publisher and the genuine LivePairs.qml via local files."""
import os
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',
    QML_DISABLE_DISK_CACHE='1',QML_XHR_ALLOW_FILE_WRITE='1',QML_XHR_ALLOW_FILE_READ='1')
from probe import *
from host import DEC
from PySide6.QtCore import QUrl,qVersion
from PySide6.QtGui import QGuiApplication,QImage
from PySide6.QtQml import QQmlEngine,QQmlComponent
from PySide6.QtTest import QTest


def one(rate):
    folder=LOCAL/'incident-20261110/frames'
    movie=folder/f'f{rate}_ev2-first.mov'
    b=movie.read_bytes()
    assert struct.unpack_from('>I',b,b.rindex(b'mdhd')+16)[0]==rate*1000
    assert struct.unpack_from('>III',b,b.rindex(b'stts')+8)==(1,1,1000)
    size,n=struct.unpack_from('>II',b,b.rindex(b'stsz')+8)
    entries,offset=struct.unpack_from('>II',b,b.rindex(b'stco')+8)
    assert n==entries==1 and offset+size<=len(b)
    data=b[offset:offset+size]
    assert struct.unpack_from('>I4s',data)==(size,b'prrf')
    assert struct.unpack_from('>HH6sH',data,16)==(3888,2912,bytes(6),65279)
    with (folder/f'f{rate}_ev2.head').open('rb') as f:
        f.seek(offset)
        assert data==f.read(size)
    meta=np.array(struct.unpack_from('>12f',data,28),dtype='f4')
    assert np.isfinite(meta).all() and meta[11]>0
    raw=subprocess.check_output([DEC,'-nostdin','-v','error','-xerror','-threads','4','-i',movie,
             '-fps_mode','passthrough','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1'])
    return np.frombuffer(raw,'<u2').reshape(2912,3888),meta,hashlib.sha256(data).hexdigest()

def until(ok):
    for _ in range(120):
        QTest.qWait(3)
        if ok():return
    raise RuntimeError('Qt file lane timeout')


def run(dest):
    dest.mkdir()
    samples={r:one(r) for r in (24,25,30)}
    qml=HERE.parent/'LivePairs.qml'
    app=QGuiApplication([])
    assert app.platformName()=='offscreen'
    eng=QQmlEngine()
    comp=QQmlComponent(eng,QUrl.fromLocalFile(str(qml)))
    if comp.isError():raise RuntimeError(comp.errorString())
    q=comp.create()
    packets=[]
    q.hdrPair.connect(lambda x:packets.append(x.toVariant() if hasattr(x,'toVariant') else x))
    result=dict(scope='Real single PRRF samples; Qt adapter + QImage + native C host build. '
                      'Host PID, clock, state and ticket IDs simulated, no panel or camera.',
                qml_sha256=sha(qml),qt=qVersion(),samples=[],cycles=[])
    old=Path.cwd()
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        try:
            os.chdir(td)
            m=Monitor(Path(td))
            for name in ('serial','ack','request'):(m.out/name).write_text('0\n')
            q.setProperty('directory',m.out.as_uri()+'/')
            q.setProperty('sourcePid',72)
            q.setProperty('permitted',True)
            for tour in range(2):
                assert q.begin()
                lease=int(q.property('lease'))
                until(lambda:(m.out/'request').read_text().startswith(f'L1 72 {lease} '))
                slots=[]
                for i,(rate,(raw,meta,pin)) in enumerate(samples.items()):
                    before=len(packets)
                    assert m.lib.host_tick() and m.lib.host_gate()
                    assert m.lib.host_offer(raw.ctypes.data,meta.ctypes.data,i+1,500000+i*41667,0)
                    assert m.lib.host_tick()
                    until(lambda:len(packets)>before)
                    packet=packets[-1]
                    pos=int(packet['slot'])
                    slots.append(pos)
                    assert packet['frameIndex']==i+1 and packet['width']==486 and packet['height']==364
                    assert packet['basePrimaries']=='P3-D65' and packet['capacityMax']==4
                    for channel in ('base','gain'):
                        img=QImage(str(m.out/packet[channel]))
                        assert not img.isNull() and (img.width(),img.height())==(486,364)
                    if not tour:
                        rgb,gain=m.pair(pos)
                        b,g=reference(raw,meta)
                        diff=[int(abs(rgb-b).max()),int(abs(gain-g).max())]
                        assert diff[0]<=2 and diff[1]<=1
                        copied=dest/f'ev2-{rate}'
                        copied.mkdir()
                        for channel in ('base','gain'):
                            shutil.copyfile(m.out/packet[channel],copied/f'{channel}.ppm')
                        result['samples'].append(dict(rate=rate,sha256=pin,wb=meta[:2].tolist(),
                            gain=float(meta[11]),nonzero=int((gain>0).sum()),max_abs_code=diff))
                assert len(set(slots))==3
                assert m.lib.host_tick() and not m.lib.host_gate()
                held=packets[-3:]
                q.releaseHdr(held[2]['serial'])
                q.releaseHdr(held[1]['serial'])
                QTest.qWait(12)
                first=m.read()[2]
                assert q.property('acked')<=first-3
                q.releaseHdr(held[0]['serial'])
                until(lambda:q.property('acked')==first)
                assert (m.out/'ack').read_text().strip()==f'L1 72 {lease} {first}'
                assert m.lib.host_tick() and m.lib.host_gate()
                result['cycles'].append(dict(slots=slots,received=q.property('received'),through=first,
                    skipped=q.property('skipped'),too_late=q.property('tooLate')))
                q.close('test-complete')
                until(lambda:not q.property('draining'))
                assert (m.out/'request').read_text().strip()=='0'
                assert not m.lib.host_tick() and not m.lib.host_gate()
        finally:os.chdir(old)
    (dest/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)


if __name__=='__main__':
    name=sys.argv[1]
    assert Path(name).name==name and name not in ('..','.')
    run(OUT/name)
