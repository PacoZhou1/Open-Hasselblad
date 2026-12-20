"""Exercise the C3 asset gate, genuine stock Lut.qml and B5 UI on desktop Qt."""
import json
import tempfile
from pathlib import Path
import c3
import test_c2 as base
from test_c2 import QGuiApplication,qt,QTest,wait,OUT,EVENTS

WARNINGS=[]
def message(kind,ctx,text):
    if text.startswith(('X2V_C3_WINDOW ','X2V_C3_SWAP ','X2V_C3_ASSETS ')):
        topic,_,body=text.partition(' ')
        EVENTS.append(dict(json.loads(body),topic=topic))
    else:
        if any(q in text for q in ['Binding loop','ReferenceError','TypeError','Unable to assign']):
            WARNINGS.append(text)
        qt.messages(kind,ctx,text)


def setup(tmp):
    result=base.setup(tmp,c3.build)
    harness=tmp/'Harness.qml'
    harness.write_text(harness.read_text().replace('    function globals(value)', '''    function lut(value) {Constants.hdrFullsizeLut=value;}
    function globals(value)'''))
    return result


def extra(win,show,shown,back,ack):
    v=win.property
    def warm(n):
        win.lut('invalidated')
        show(n)
        wait(lambda:v('isOwned'))
        assert v('shared') and not v('layerVisible')
        assert not v('pageLoaded') and v('detached')
        QTest.qWait(65)
        assert v('isOwned') and v('shared') and not v('layerVisible')
    def seen(n,event):
        return next(x for x in EVENTS if x.get('event')==event and x.get('serial')==n)
    warm(13)
    win.lut('image://lutstore/LUT/3-1')
    shown()
    assert seen(13,'warm-invalidated')['canWarm']
    assert seen(13,'first-swap')['showing']
    win.lut('invalidated')
    back()
    warm(14)
    back()
    dt=seen(14,'leave-no-swap')['t']-seen(14,'request')['t']
    assert 850<=dt<=1250,dt
    win.lut('none')
    show(15)
    QTest.qWait(2050)
    back()
    assert seen(15,'leave-not-ready')['none']
    win.lut('invalidated')
    show(16)   # gain-16.ppm intentionally missing
    wait(lambda:16 in ack())
    back()
    assert any(x.get('serial')==16 and x.get('failed') and x['event'].startswith('leave-') for x in EVENTS)
    warm(17)
    win.setPhase('playing')
    back()
    win.setPhase('paused')
    warm(18)
    win.setProperty('safe',False)
    back()
    win.setProperty('safe',True)
    warm(19)
    win.globals(False)
    back()
    assert [x['serial'] for x in EVENTS if x.get('event')=='request' and x['serial']>=13]==[13,14,17,18,19]
    wait(lambda:len(ack())==19)
    assert sorted(ack())==list(range(1,20))
    assert not v('trialConflict') and v('pageLoaded') and not WARNINGS,WARNINGS
    return dict(ack_order=ack(),warmup_timeout_ms=dt,post_restore_photo_loaded=v('pageLoaded'),
        asset_checks=['invalidated->ready->swap->revoked','LUT timeout','none refused','missing gain',
                      'resume during warmup','page lost during warmup','grant revoked during warmup'],
        binding_warnings=WARNINGS)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(message)
    with tempfile.TemporaryDirectory(dir=OUT)as d:
        base.check(Path(d),setup=setup,extra_cases=extra,output='c3.json')
