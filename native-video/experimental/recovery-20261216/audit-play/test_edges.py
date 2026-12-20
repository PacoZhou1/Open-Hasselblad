"""Exercise the packaged Qt histogram renderer, using only saved snapshots."""
import json, os, tarfile, sys, hashlib
from pathlib import Path
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
base=Path(__file__).resolve().parents[4]/'local-verification/recovery-20261216'
q=base/'audit-play'/'edges';q.mkdir(parents=True,exist_ok=True)
ver=sys.argv[1] if len(sys.argv)>1 else '20261216a4'
rel=base/ver/'release'
m=json.loads((rel/'manifest.json').read_text())
with tarfile.open(rel/m['package']) as t:
    for name in ('ExposureAssistOverlay.qml','ExposureAssistData.js'):
        k=next(k for k in m['files'] if k.endswith('/'+name))
        b=t.extractfile('payload'+k).read()
        assert hashlib.sha256(b).hexdigest()==m['files'][k]
        (q/name).write_bytes(b)
(q/'Test.qml').write_text('''import QtQuick
import "ExposureAssistData.js" as Decoder
Rectangle {
    width:1024;height:768;color:"#404040"
    id:root
    property var status:Decoder.decode(null,0)
    function apply(text,offset) {
        var frame=JSON.parse(text)
        status=Decoder.decode(frame,frame.epoch_ms+offset,{})
    }
    ExposureAssistOverlay {
        anchors.fill:parent;id:panel
        histogramData:root.status.histogram
        histogramValid:root.status.valid
        histogramAxis:root.status.histogramAxis
        rawHighValid:root.status.highValid;rawLowValid:root.status.lowValid
        high:root.status.high;low:root.status.low
    }
    property int px:panel.panelX
    property int py:panel.panelY
}''')
app=QGuiApplication([])
v=QQuickView()
v.setSource(QUrl.fromLocalFile(str(q/'Test.qml')))
v.show()
r=v.rootObject()
assert r,v.errors()
QTest.qWait(90)
sample=json.loads((base/'device'/'20261216a4'/'50-human'/'hist.json').read_text())
zeros=[0,0,0]
total=sum(sample['sample_count'])
rows={}
def snap(key,raw,low,high,edges,dt=0):
    r.apply(json.dumps(raw),dt)
    QTest.qWait(65)
    img=v.grabWindow()
    assert img.width()==1024
    crop=img.copy(r.property('px'),r.property('py'),224,80)
    assert crop.save(str(q/(key+'.png')))
    def bar(x):return sum(crop.pixelColor(x,8+y).red()>120 for y in range(48))
    left,right=bar(32),bar(191)
    colors=['#ff5b5b','#66db96','#75aeff']
    def lit(x):return [crop.pixelColor(x,22+i*18).name()==c for i,c in enumerate(colors)]
    row=dict(left=left,right=right,low=lit(19),high=lit(205))
    print(key,row)
    rows[key]=row
    assert lit(19)==low and lit(205)==high
    assert [left>0,right>0]==edges
def make(a,b):
    bins=[0]*256
    bins[0]=sum(a);bins[255]=sum(b);bins[90]=total-sum(a)-sum(b)
    return dict(sample,floor_count=a,clipped_count=b,raw_mass=bins)
none=[False]*3;all3=[True]*3
snap('saved-a4',sample,all3,all3,[True,True])
snap('shadow',make(sample['sample_count'],zeros),all3,none,[True,False])
snap('white',make(zeros,sample['sample_count']),none,all3,[False,True])
snap('one-each',make([1,0,0],[0,0,1]),none,none,[True,True])
snap('mid',make(zeros,zeros),none,none,[False,False])
snap('colors',make([112,222,111],[11,23,11]),[True,False,False],[False,True,False],[True,True])
snap('stale',sample,none,none,[False,False],1501)
snap('corrupt',dict(sample,raw_mass=[0]*256),none,none,[False,False])
v.close()
(q/'result.json').write_text(json.dumps(dict(package=ver,rows=rows),indent=2)+'\n')
