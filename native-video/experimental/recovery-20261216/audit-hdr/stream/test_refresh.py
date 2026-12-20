"""Real Qt async table handovers with delayed synthetic 28x28 table responses."""
import sys
import time
import json
import tempfile
from pathlib import Path
from test_c3 import base,QGuiApplication,qt,QTest,wait,OUT,EVENTS,message,WARNINGS
import refresh
import c3
sys.path.insert(1,str(Path(__file__).resolve().parents[2]))
import hdr_demand


class Delayed(qt.LutStore):
    def requestImage(self,identifier,size,requested):
        delay={'LUT/3-24':.095,'LUT/3-31':.095,'LUT/3-32':.68,'LUT/3-33':.13}
        if identifier in delay:
            time.sleep(delay[identifier]) # only the test fixture image loader thread
        return super().requestImage(identifier,size,requested)


def log(kind,ctx,text):
    if text.startswith('X2V_HDR_REFRESH '):
        EVENTS.append(dict(json.loads(text.partition(' ')[2]),topic='X2V_HDR_REFRESH'))
    else:
        message(kind,ctx,text.replace('X2V_C4_','X2V_C3_'))


def build(name,b):
    data=hdr_demand.build(name,b)
    if name=='C2HdrWindow.qml':
        data=c3.swap(data.decode(),'if (!view.ready && !view.canWarm) return;',
                     'if (!view.ready) return;').encode()
    return refresh.build(name,data)


def setup(tmp):
    p=base.setup(tmp,build)
    f=tmp/'Harness.qml'
    f.write_text(c3.swap(f.read_text(),'    function globals(value)', '''    function lut(value) {Constants.hdrFullsizeLut=value;}
    function head(value) {Constants.panelHeadRoom=value;}
    readonly property bool confirmed: !!lane.view && lane.view.tableReady
    readonly property string landed: lane.view ? lane.view.landedUrl : ""
    property bool monitoring: false
    property bool drop: false
    onLayerVisibleChanged: if(monitoring && !layerVisible) {
        drop=true;
        if(lane.view)lane.view.assets("visibility-drop")
    }
    function globals(value)'''))
    return p


def extra(win,show,shown,back,ack):
    v=win.property
    url=lambda n:'image://lutstore/LUT/'+n
    def switch(n):
        win.lut(url(n))
    def seen(n,event):
        return next(x for x in EVENTS if x.get('serial')==n and x.get('event')==event)
    def begin(i):
        switch('3-1')
        show(i)
        shown()
        wait(lambda:v('landed')==url('3-1'))
    begin(13)
    win.setProperty('monitoring',True)
    switch('3-24')
    QTest.qWait(25)
    assert v('layerVisible') and not v('confirmed') and v('landed')==url('3-1')
    win.head(2.9565000534)
    wait(lambda:v('landed')==url('3-24'))
    switch('3-33')
    QTest.qWait(25)
    switch('3-31')
    QTest.qWait(30)
    assert not v('confirmed') and v('layerVisible')
    wait(lambda:v('landed')==url('3-31'))
    win.setProperty('monitoring',False)
    assert not v('drop'),[x for x in EVENTS if x.get('event')=='visibility-drop'][:2]
    assert seen(13,'updated-swap')['wanted']==url('3-24')
    assert not any(x.get('serial')==13 and x.get('event')=='updated-swap' and
                   x.get('wanted')==url('3-33') for x in EVENTS)
    win.revoke()
    back()
    begin(14)
    switch('3-32')
    wait(lambda:not v('shared'))
    back()
    dt=seen(14,'timeout')['t']-seen(14,'retain')['t']
    assert 425<=dt<=620,dt
    begin(15)
    switch('2-17')
    wait(lambda:not v('layerVisible'),100)
    back()
    begin(17)
    switch('3-33')
    win.lut('invalidated')
    wait(lambda:not v('layerVisible'),100)
    back()
    begin(18)
    switch('3-33')
    win.setPhase('playing')
    wait(lambda:not v('layerVisible'),100)
    back()
    wait(lambda:len(ack())==17)
    assert sorted(ack())==list(range(1,16))+[17,18]
    assert not WARNINGS and not v('trialConflict') and v('pageLoaded'),WARNINGS
    return dict(ack_order=ack(),timeout_ms=dt,drop_in_normal_refresh=v('drop'),
        extra=['stock async retain','superseded update','stall bounded','wrong LUT class',
               'invalidated while loading','resume while loading'],binding_warnings=WARNINGS)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(log)
    qt.LutStore=Delayed
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        base.check(Path(d),setup=setup,extra_cases=extra,output='refresh.json')
