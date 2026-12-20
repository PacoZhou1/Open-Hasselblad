"""Hold a displayed frame while its two successors age out before a UI poll."""
from qt_wire import *
import time

def exercise(path, recovery):
    app=QGuiApplication([])
    engine=QQmlEngine()
    c=QQmlComponent(engine,QUrl.fromLocalFile(str(HERE.parent/'LivePairs.qml')))
    assert not c.isError(),c.errorString()
    q=c.create()
    raw,meta,digest=one(24)
    packets=[]
    q.hdrPair.connect(lambda value:packets.append(value.toVariant()))
    m=Monitor(path)
    for k in ('request','serial','ack'):(m.out/k).write_text('0\n')
    q.setProperty('directory',m.out.as_uri()+'/')
    q.setProperty('sourcePid',72)
    q.setProperty('permitted',True)
    assert q.begin()
    v=q.property
    until(lambda:(m.out/'request').read_text().startswith(f'L1 72 {int(v("lease"))} '))
    def submit(i):
        assert m.lib.host_tick() and m.lib.host_gate()
        assert m.lib.host_offer(raw.ctypes.data,meta.ctypes.data,i,1000000+i*83333,0)
        assert m.lib.host_tick() and m.read()[4]==i
    submit(1)
    until(lambda:len(packets)==1)
    original=[sha(m.out/(n+'0.ppm')) for n in ('base','gain')]
    # Freeze Qt dispatch only; the next two source frames are published normally.
    submit(2)
    time.sleep(.083)
    submit(3)
    time.sleep(.130)
    until(lambda:v('tooLate')==1)
    QTest.qWait(52)
    assert v('lastNative')==3 and v('acked')==0 and len(packets)==1
    assert m.lib.host_tick()
    ready=bool(m.lib.host_gate())
    print('front=1 lost=2 late=3 next-slot-available=',ready,flush=True)
    assert ready==recovery
    if recovery:
        assert (m.out/'ack').read_text()==f"D1 72 {int(v('lease'))} 3.\n"
        submit(4)
        until(lambda:len(packets)==2)
        assert packets[1]['slot']==2 and packets[1]['frameIndex']==4
        assert [sha(m.out/(n+'0.ppm')) for n in ('base','gain')]==original
        assert v('streaming') and v('acked')==0
        q.releaseHdr(packets[0]['serial'])
        until(lambda:v('acked')==3)
        q.releaseHdr(packets[1]['serial'])
        until(lambda:v('acked')==4)
    else:
        q.releaseHdr(packets[0]['serial'])
        until(lambda:v('acked')==3)
    q.close('finished')
    until(lambda:not v('draining'))
    assert not m.lib.host_tick() and not m.lib.host_gate()
    return dict(recovered=ready,frames=[z['frameIndex'] for z in packets],
                late=int(v('tooLate')),ack=int(v('acked')),packet=digest)

if __name__=='__main__':
    prev=Path.cwd()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        try:
            os.chdir(tmp)
            receipt=exercise(Path(tmp),True)
        finally:
            os.chdir(prev)
    assert receipt['frames']==[1,4] and receipt['late']==1 and receipt['ack']==4
    receipt.update(wire=sha(HERE/'wire.inc'), adapter=sha(HERE.parent/'LivePairs.qml'),
                   scope='Host UI dispatch stalled, same original 24fps test sample and synthetic sequence')
    (OUT/'interrupted-v3.json').write_text(json.dumps(receipt,indent=2)+'\n')
