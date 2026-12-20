"""Native host producer through the packaged monitor adapter to a real offscreen Qt swap."""
import json,sys,time,os,tempfile
from pathlib import Path
from test_live import HERE,W,setup,content,h,qt,wait,step,one
sys.path.insert(0,str(HERE/'monitor'))
import cadence

def play(tmp,rel):
    pack=content(rel)
    expected=W/'monitor/v3/fast/24/quality24.so'
    assert pack['libx2v_quality24_'+rel.parent.name+'.so']==expected.read_bytes()
    mock=cadence.Monitor(tmp)
    inbox=setup(tmp,pack)
    qml=tmp/'Harness.qml'
    s=one(qml.read_text(),'property int injectedPid:275','property int injectedPid:72')
    s=one(s,inbox.as_uri(),mock.out.as_uri())
    s=one(s,'    property int got:wire.received','''    property int got:wire.received
    property double lastSource:wire.lastSource
    property int posted:lane.view ? lane.view.submittedCount : 0
    property int displayed:lane.view ? lane.view.lastIndex : -1
    onPostedChanged: if (posted>0) win.observe("post",lane.view.lastPresent)''')
    qml.write_text(s)
    probe = os.environ.get('X2V_PRESENT_PROBE')
    if probe:
        p=tmp/'C2Surface.qml'
        body=p.read_text()
        body=one(body,'    function queuePair(v) {','''    function probe(stage,v) {
        var n=v?v.frameIndex:0;
        if(n>=43 && n<=51)
            console.info("X2V_C3_WINDOW "+JSON.stringify({event:"probe",stage:stage,frame:n,
              t:Date.now(),ms:v?Date.now()-v.stampMs:-1,table:tableReady,retained:retaining,
              front:lastIndex,head:landedHead,mode:Constants.panelHeadRoom,owned:control.owned}));
    }
    onTableReadyChanged: if (front && snap) probe("table",snap)
    function queuePair(v) {
        probe("receive",v);''')
        for call,stage in [('commitPair(slot)','loaded'),('rejectPair(slot,why)','reject')]:
            marker='    function '+call+' {'
            body=one(body,marker,marker+'\n        probe("'+stage+'",slot.packet);')
        p.write_text(body)
    for n in ('serial','ack','request'):(mock.out/n).write_text('0\n')
    engine=h.base.QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',h.Delayed())
    engine.load(h.base.QUrl.fromLocalFile(str(qml)))
    assert engine.rootObjects(),(h.WARNINGS,qt.WARN)
    w=engine.rootObjects()[0]
    v=w.property
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    movie=cadence.LOCAL/'rawpair-20261017/classonly-24fps.mov'
    decoded,decode_s=cadence.samples(movie)
    sample=decoded.popleft()
    assert w.startLive()
    wait(lambda:(mock.out/'request').read_text().startswith(f'L1 72 {int(v("owner"))} '))
    start=time.monotonic()
    publish=[];present=[];sent=0;tick=0
    while time.monotonic()-start<8:
        now=time.monotonic()
        if now>=tick:
            mock.lib.host_tick();tick=now+.012
        if sample is not None and now-start>=sent/12:
            if isinstance(sample,Exception):raise sample
            i,raw,meta=sample
            assert i==sent*2
            if mock.lib.host_offer(raw.ctypes.data,meta.ctypes.data,i+1,round(1e6*(i+1)/24),0):
                publish.append(i+1)
            sent+=1
            sample=decoded.popleft() if decoded else None
            if sent in (9,24,40):w.table('3-'+str(sent))
        step(3)
        if v('layerVisible') and v('displayed')>0:
            if not present or present[-1]['frame']!=v('displayed'):
                present.append(dict(frame=v('displayed'),ms=round((time.monotonic()-start)*1000,2)))
        if not sample and v('released') and v('retired'):break
    state=dict(archive_decode_seconds=decode_s,sent=sent,published=publish,received=v('got'),ack=v('ack'),stale=v('stale'),shown=len(present),
        edges=[e for e in h.EDGES if e[1] in ('high','showing')],present=present,exit=v('exitReason'))
    print({k:i for k,i in state.items()if k not in ('published','present')},flush=True)
    assert sent==52 and v('released') and v('retired')
    assert v('got')==len(publish) and v('ack')==len(publish)
    assert [e[2] for e in state['edges']if e[1]=='high']==[True,False]
    assert [e[2] for e in state['edges']if e[1]=='showing']==[True,False]
    ids=[a['frame']for a in present]
    assert sorted(set(ids))==ids and set(ids)<=set(publish)
    assert len(ids)>=45 and not h.WARNINGS and not v('shared')
    state.update(max_ms=round(max(b['ms']-a['ms'] for a,b in zip(present,present[1:])),2),
       mode='pc, archived 24p, simulated pid and HAL, real P6, Qt software and simulated LUTs',
       package=json.loads((rel/'manifest.json').read_text())['sha256'])
    if probe:
        print([e for e in h.EVENTS if e.get('event')=='probe'])
    else:(rel.parent/'present.json').write_text(json.dumps(state,indent=2)+'\n')
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)
if __name__=='__main__':
    app=h.QGuiApplication([])
    assert app.platformName()=='offscreen'
    h.qt.qInstallMessageHandler(h.message)
    cwd=Path.cwd()
    try:
        with tempfile.TemporaryDirectory(dir=W) as d:
            os.chdir(d)
            version = sys.argv[1] if len(sys.argv) > 1 else '20261217t8'
            assert version == '20261217t8'
            play(Path(d),W/version/'release')
    finally:os.chdir(cwd)
