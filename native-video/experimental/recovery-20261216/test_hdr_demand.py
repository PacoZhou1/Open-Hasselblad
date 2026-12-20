"""Run the panel harness against a signed-off local payload and the body's idle sentinel."""
import sys
from pathlib import Path
import tempfile
import json
from verify_release import read_version, E
sys.path.insert(0,str(Path(__file__).parent/'audit-hdr/stream'))
from test_c3 import base, QGuiApplication,qt,QTest,wait,OUT,EVENTS,message,WARNINGS

VERSION=sys.argv[1]
_,parts=read_version(VERSION)
def setup(tmp):
    p=base.setup(tmp,lambda key,data:next(v for k,v in parts.items() if k.endswith('/'+key)))
    def change(k,a,b):
        f=tmp/k;s=f.read_text();assert s.count(a)==1
        f.write_text(s.replace(a,b))
    change('com/hasselblad/constants/Constants.qml','lutNone:"none"','lutNone:"image://lutstore/-"')
    change('Harness.qml','    function globals(value)','    function lut(value) {Constants.hdrFullsizeLut=value;}\n    function globals(value)')
    return p
def extra(w,show,shown,back,ack):
    v=w.property
    def idle(n):
        w.lut('image://lutstore/-')
        show(n)
        wait(lambda:v('isOwned'))
        assert v('shared') and not v('layerVisible')
    idle(13)
    w.lut('image://lutstore/LUT/3-1')
    shown()
    w.revoke()
    back()
    idle(14)
    # The LUT lease is released before restoring the album and finishing
    # the separate 4 x 65ms drain. Check both deadlines independently.
    wait(lambda:not v('shared') and not v('layerVisible'),1150)
    back()
    acts=[x for x in EVENTS if x.get('topic','').endswith('_WINDOW')]
    fired=next(x for x in acts if x.get('event')=='request' and x.get('serial')==14)
    thrown=next(x for x in acts if x.get('event')=='leave-no-swap' and x.get('serial')==14)
    done=next(x for x in acts if x.get('event')=='restored' and x.get('epoch')==fired['epoch'])
    timeout=thrown['t']-fired['t'];drain=done['t']-thrown['t']
    assert 850<timeout<=1100 and 0<=drain<=365, (timeout,drain)
    idle(15)
    w.setPhase('playing')
    back()
    wait(lambda:len(ack())==15)
    assert sorted(ack())==list(range(1,16)) and not WARNINGS
    assert not v('trialConflict') and not v('shared')
    return dict(order=ack(),idle_to_valid=True,timeout_no_table_ms=timeout,drain_ms=drain,resume_during_request=True)
if __name__=='__main__':
    app=QGuiApplication([])
    qt.qInstallMessageHandler(lambda ty,ctx,text:message(ty,ctx,text.replace("X2V_C4_","X2V_C3_")))
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        base.check(Path(d),setup=setup,extra_cases=extra,output=VERSION+'.json')
