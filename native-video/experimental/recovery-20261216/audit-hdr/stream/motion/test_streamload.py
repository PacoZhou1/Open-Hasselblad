"""Clocked publication and startup-stall fault injection. No live services."""
import os
import time
import json
import tempfile
import sys
from pathlib import Path
from test_joint import prepare,base,qt,QGuiApplication,OUT,mw,step,wait,EVENTS,WARNINGS,log,Delayed


def case(tmp,period_ms,warmup_ms):
    EVENTS.clear();WARNINGS.clear()
    _,hashes=prepare(tmp)
    if warmup_ms:
        file=tmp/'C2Surface.qml'
        file.write_text(mw.one(file.read_text(),'    onFrameSwapped: {',
            '    onFrameSwapped: {\n        if (Date.now()-started<%d) return;'%warmup_ms))
    folder=tmp/'motion'
    for name in ('base','gain'):
        for i in range(33,97):
            os.link(folder/f'{name}-{(i-1)%16+1}.ppm',folder/f'{name}-{i}.ppm')
    engine=base.QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',Delayed())
    engine.load(base.QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert engine.rootObjects()
    w=engine.rootObjects()[0]
    v=w.property
    arr=lambda k:v(k).toVariant()
    wait(lambda:w.isVisible())
    w.setProperty('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    w.setProperty('trial',True)
    assert w.start()
    def state(n):
        w.feedState(json.dumps(dict(source='test.mov',generation=100+n,phase='playing',
                duration=5,position=n*.02,seekable=True)))
    state(0)
    start=time.monotonic()
    live=set()
    beats=[];skipped=[]
    sent=0;receipt_no=0;peak=0
    def release():
        nonlocal receipt_no
        notices=arr('receipts')
        for line in notices[receipt_no:]:
            fields=line.split()
            assert fields[0]=='M1' and len(fields)==5
            watermark,*keep=map(int,fields[1:])
            assert watermark<=sent
            live.difference_update([s for s in live if s<=watermark and s not in keep])
        receipt_no=len(notices)
    for tick in range(1,97):
        release()
        if len(live)<3:
            sent+=1
            live.add(sent)
            peak=max(peak,len(live))
            w.serial(f'{tick+100}\ntest.mov\nM1 {sent} {148+tick}\n')
        else:
            skipped.append(tick)
            w.serial(f'{tick+100}\ntest.mov\nM0 {sent} 0\n')
        if tick%7==0:state(tick)
        if tick==38:w.table('3-24')
        if tick==62:w.table('3-31')
        step(max(1,round(tick*period_ms-(time.monotonic()-start)*1000)))
        if v('layerVisible'):
            w.setProperty('monitoring',True)
            beats.append([tick,v('landed')])
    w.setProperty('monitoring',False)
    wait(lambda:v('landed')==sent)
    end_elapsed=round((time.monotonic()-start)*1000)
    result=dict(input_ms=period_ms,observer_withheld_ms=warmup_ms,samples=beats,
        emitted=sent,peak_live=peak,no_slot=skipped,presented=v('presented'),
        elapsed_ms=end_elapsed,drops=v('drops'),leases=v('epoch'),hashes=hashes)
    w.stop()
    wait(lambda:v('released') and not v('shared') and v('pageLoaded'))
    wait(lambda:len(arr('acks'))==sent)
    release()
    assert sorted(arr('acks'))==list(range(1,sent+1))
    assert not live and not WARNINGS and not v('trialConflict'),(live,WARNINGS)
    result['matched_receipts']=len(arr('acks'))
    result['updates']=[e for e in EVENTS if e.get('topic')=='X2V_HDR_REFRESH']
    print({k:v for k,v in result.items() if k not in ('samples','updates','hashes')},flush=True)
    assert result['leases']==1 and len(beats)>50
    assert all(a[1]<=b[1] for a,b in zip(beats,beats[1:]))
    assert beats[0][0]*period_ms>=warmup_ms-20
    w.close();engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)
    return result


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    suffix=''
    if '--carry' in sys.argv:
        import carry
        plain=mw.build
        mw.build=lambda name,blob:carry.build(name,plain(name,blob))
        suffix='-carry'
    app=QGuiApplication([])
    qt.qInstallMessageHandler(log)
    summary=dict(scope='Qt software offscreen, injected serial clock, three-slot modeled pressure. Native image payloads, synthetic LUT delay. No physical performance inference.',cases=[])
    for cadence,hold in ((40,0),(20,335)):
        with tempfile.TemporaryDirectory(dir=OUT) as d:
            summary['cases'].append(case(Path(d),cadence,hold))
    (OUT/('stress'+suffix+'.json')).write_text(json.dumps(summary,indent=2)+'\n')
