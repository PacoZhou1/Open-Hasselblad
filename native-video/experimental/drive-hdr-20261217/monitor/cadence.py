"""Paced 12 Hz local protocol test, not a camera framerate benchmark."""
from qt_wire import *
import tarfile


def adapter(tmp,archive):
    if archive:
        meta=json.loads(archive.with_name('manifest.json').read_text())
        assert sha(archive)==meta['sha256']
        with tarfile.open(archive) as t:
            def read(name):
                key=next(k for k in meta['files'] if k.endswith('/'+name))
                data=t.extractfile('payload'+key).read()
                assert hashlib.sha256(data).hexdigest()==meta['files'][key]
                return data
            path=tmp/'LivePairs.qml'
            path.write_bytes(read('LivePairs.qml'))
            lib=read('libx2v_quality24_'+meta['version']+'.so')
            assert lib==(OUT/'v3/fast/24/quality24.so').read_bytes()
            assert read('LivePairs.qml')==(HERE.parent/'LivePairs.qml').read_bytes()
        return path,meta['sha256']
    return HERE.parent/'LivePairs.qml',None


def samples(movie):
    # This simulates a live sensor, which never waits for an archive decoder.
    # Decode before the Qt clock starts. Drop the 52 samples as they are
    # consumed, keep the same arrival cadence and 100 ms age limit as on body.
    from collections import deque
    t=time.monotonic()
    frames=deque(f for f in read_frames(movie,count=104) if not f[0]%2)
    assert [f[0] for f in frames]==list(range(0,104,2))
    return frames,round(time.monotonic()-t,4)


def play(tmp,archive):
    movie=LOCAL/'rawpair-20261017/classonly-24fps.mov'
    qml,pin=adapter(tmp,archive)
    m=Monitor(tmp)
    for name in ('serial','ack','request'):(m.out/name).write_text('0\n')
    eng=QQmlEngine()
    comp=QQmlComponent(eng,QUrl.fromLocalFile(str(qml)))
    if comp.isError():raise RuntimeError(comp.errorString())
    q=comp.create()
    q.setProperty('directory',m.out.as_uri()+'/')
    q.setProperty('sourcePid',72)
    q.setProperty('permitted',True)
    packets=[];exits=[];ack=[];delays=[];requests=set();read_times=[]
    q.hdrPair.connect(lambda x:packets.append(x.toVariant() if hasattr(x,'toVariant') else x))
    q.withdrawn.connect(lambda why:exits.append(why))
    fifo,decode_s=samples(movie)
    item=fifo.popleft()
    assert q.begin()
    lease=int(q.property('lease'))
    until(lambda:(m.out/'request').read_text().startswith(f'L1 72 {lease} '))
    start=time.monotonic()
    seen=0;front=None;issued=[];skips=0;ready=0
    trace=m.lib.host_trace
    trace.argtypes=[ct.c_int];trace.restype=ct.c_uint64
    transitions=[]
    def record(action):
        if not os.environ.get('X2V_TIMING_TRACE'):return
        v=[trace(i) for i in range(10)]
        s=[*v[:8],int(q.property('lastNative')),int(q.property('acked')),int(q.property('tooLate')),seen]
        if action=='tick' and transitions and transitions[-1]['state']==s:return
        transitions.append(dict(action=action,state=s,
            remaining=v[8]-v[9],wall=int(m.lib.host_now()),request=(m.out/'request').read_text().strip(),
            t=round((time.monotonic()-start)*1000,2)))
    def drain():
        nonlocal seen,front
        if len(packets)>seen:
            for packet in packets[seen:]:
                t=time.perf_counter_ns()
                delays.append(int(m.lib.host_now()-packet['stampMs']))
                for key in ('base','gain'):
                    img=QImage(str(m.out/packet[key]))
                    assert (img.width(),img.height())==(486,364)
                read_times.append((time.perf_counter_ns()-t)/1e6)
                if front is not None:q.releaseHdr(front)
                front=packet['serial']
            seen=len(packets)
    while True:
        now=time.monotonic()
        if (exits and item is not None) or now-start>=8:
            record('unexpected-exit')
            raise AssertionError((seen,len(issued),skips,exits,transitions[-4:]))
        if now>=ready:
            m.lib.host_tick()
            record('tick')
            ready=now+.012
            requests.add((m.out/'request').read_text().strip())
        drain()
        if not exits and item is not None and now-start>=len(issued)/12:
            if isinstance(item,Exception):raise item
            index,raw,meta=item
            assert index==len(issued)*2
            ok=m.lib.host_offer(raw.ctypes.data,meta.ctypes.data,index+1,
                                round(1e6*(index+1)/24),0)
            record("offer" if ok else "refused")
            skips+=int(not ok)
            issued.append(round((now-start)*1000,2))
            item=fifo.popleft() if fifo else None
        if item is None and now-start>=len(issued)/12+.1:
            if front is not None:
                q.releaseHdr(front); front=None
            if not q.property('draining') and exits:
                break
        QTest.qWait(2)
    if os.environ.get('X2V_TIMING_TRACE'):
        report=dict(rows=transitions,frames=[p['frameIndex'] for p in packets],
                    late=q.property('tooLate'),skipped=q.property('skipped'),acked=q.property('acked'),
                    arrivals=issued,offer_errors=skips,delays=delays)
        f=OUT/('trace-'+str(time.time_ns())+'.json')
        f.write_text(json.dumps(report))
        print('trace',f.name,'missing',sorted(set(range(1,104,2))-set(report['frames'])),
              report['late'],report['skipped'],report['acked'],flush=True)
    assert not fifo
    assert 4.20<=issued[-1]/1000<=4.35,issued[-3:]
    assert len(issued)==52 and exits==['monitor-stalled'] and not q.property('streaming')
    assert [p['frameIndex'] for p in packets]==list(range(1,104,2)),(len(packets),skips)
    assert q.property('acked')==52 and q.property('skipped')==q.property('tooLate')==0
    assert (m.out/'request').read_text().strip()=='0'
    assert not m.lib.host_tick() and not m.lib.host_gate()
    assert len(requests)>12
    return dict(scope='Paced host replay: 24p archived movie, one of every two decoded samples, synthetic PID and frame ticket. '
                      'Decode is separate from display timing. Includes real QML file IO, QImage decoding and retirement. No live camera, display, or performance claim.',
                package_sha256=pin,adapter=sha(qml),movie=sha(movie),qt=qVersion(),
                archive_decode_seconds=decode_s, source_gap_max_ms=round(max(np.diff(issued)),3),
                sent=len(issued),received=len(packets),source_span_ms=issued[-1]-issued[0],
                request_values=len(requests),exits=exits,acked=q.property('acked'),
                skipped=q.property('skipped'),late=q.property('tooLate'),
                host_to_qml_ms_p50_p95_max=pct(delays),qimage_load_ms_p50_p95_max=pct(read_times))


if __name__=='__main__':
    path=OUT/sys.argv[1]
    assert path.parent==OUT and path.suffix=='.json' and not path.exists()
    archive=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
    app=QGuiApplication([])
    assert app.platformName()=='offscreen'
    old=Path.cwd()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        try:
            os.chdir(tmp)
            out=play(Path(tmp),archive)
        finally:os.chdir(old)
    path.write_text(json.dumps(out,indent=2)+'\n')
    print(out)
