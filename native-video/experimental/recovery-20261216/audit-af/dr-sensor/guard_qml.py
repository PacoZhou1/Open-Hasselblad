"""Isolated QML boundary smoke test: local B5 tar strings only. No device or camera imports."""
import json
import os
from pathlib import Path
import tempfile
import tarfile
os.environ['QML_DISABLE_DISK_CACHE']='1'

from PySide6.QtCore import QCoreApplication, QUrl, qVersion
from PySide6.QtQml import QQmlComponent, QQmlEngine
from exposure import R
from guard_wire import bind_guard

TARGET='20261216b5'
OUT=R/'audit-af/dr-sensor'


def boundary():
    with tarfile.open(R/TARGET/'release'/f'x2v-{TARGET}-package.tar') as t:
        def read(suffix):
            n,=[n for n in t.getnames() if n.endswith('/'+suffix)]
            return t.extractfile(n).read().decode()
        main,decoder=read('main.qml'),read('ExposureAssistData.js')
    new,lib=bind_guard(main,decoder)
    for k in ['Timer {','FileRequests.read(','stepQuickAdjust(','setQuickAdjust(','Camera.']:
        assert main.count(k)==new.count(k) and k not in lib[len(decoder):]
    body=new[new.index('    property bool rawHistogramEnabled:'):new.index('    readonly property var exposureLiveModel:')]
    # External dependencies of the extracted boundary: deterministic clock and state.
    source="""import QtQml
import "ExposureAssistData.js" as ExposureAssistData
QtObject {
    id: root
    property double testNow: 1
    property int publishedSourcePid: 0
    property QtObject state: QtObject { id:rec; property string session:"up"; property string phase:"recording"
        property bool fresh:true; property bool usbHold:false }
    property QtObject recordState: QtObject { id:recorder; property bool videoMode:true; property int rawRate:24 }
    property QtObject transition: QtObject { id:modeTransition; property bool active:false }
    function feed(s:string):string {
        rawExposureNow=testNow;
        acceptRawExposureFrame(JSON.parse(s), publishedSourcePid, rawExposureGeneration);
        return JSON.stringify(rawGuardStatus);
    }
    function peek():string { return JSON.stringify(rawGuardStatus); }
    function phaseTest(s:string) { rec.phase=s; }
""" + body.replace('Date.now()', 'root.testNow')+'\n}'
    return source,lib,dict(main_bytes=len(new.encode())-len(main.encode()),
                           decoder_bytes=len(lib.encode())-len(decoder.encode()))

def test():
    source,lib,size=boundary()
    group=json.loads((R/'device/dr-b5-24-0-take.json').read_text())['hist']
    app=QCoreApplication([])
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        (Path(tmp)/'ExposureAssistData.js').write_text(lib)
        engine=QQmlEngine()
        component=QQmlComponent(engine)
        component.setData(source.encode(),QUrl.fromLocalFile(str(Path(tmp)/'Boundary.qml')))
        assert component.isReady(),component.errorString()
        obj=component.create()
        assert obj is not None
        def feed(raw):
            obj.setProperty('testNow',raw['epoch_ms']+10)
            return json.loads(obj.feed(json.dumps(raw)))
        obj.setProperty('publishedSourcePid',group[0]['pid'])
        obj.setProperty('testNow',group[0]['epoch_ms']-1)
        obj.setProperty('rawHistogramEnabled',True)
        real=[feed(raw) for raw in group]
        assert all(v['valid'] and not v['advice12'] for v in real), real
        obj.phaseTest('finalizing')
        assert not json.loads(obj.peek())['valid']
        obj.setProperty('rawHistogramEnabled',False)
        obj.setProperty('testNow',group[0]['epoch_ms']-1)
        obj.phaseTest('recording')
        obj.setProperty('rawHistogramEnabled',True)
        synthetic=[]
        for raw in group:
            mass=[0]*256
            mass[40],mass[241],mass[255]=42878,330,1200
            altered=dict(raw,raw_mass=mass,clipped_count=[240,720,240],raw_max=[64688]*3)
            result=feed(altered)
            assert result['valid'] and feed(altered)==result
            synthetic.append(result['advice12'])
        assert synthetic==[0,-4,-8],synthetic
        obj.setProperty('rawExposureNow',group[-1]['epoch_ms']+901)
        assert not json.loads(obj.peek())['valid']
        obj.setProperty('rawHistogramEnabled',False)
        assert obj.property('rawGuardState') is None
        return dict(qt=qVersion(),boundary_only=True,real_m_ids=[v['frame'] for v in real],
                    synthetic_highlights_twelfths=synthetic,duplicates_stop_expiry_disable=True,
                    growth=size,new_timers_or_reads_or_writes=0)


if __name__=='__main__':
    print(json.dumps(test(),indent=2))
