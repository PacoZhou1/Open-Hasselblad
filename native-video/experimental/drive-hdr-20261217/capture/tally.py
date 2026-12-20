"""Offscreen QML regression: real state functions, real overlay. No simulated shutter event."""
from pathlib import Path
import os,json,sys,tempfile,tarfile,hashlib
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QML_DISABLE_DISK_CACHE='1')
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtTest import QTest
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
OUT=ROOT/'local-verification/drive-hdr-20261217'
F=OUT/'capture'
def slice_of(s,start,end):
    i=s.index(start)
    return s[i:s.index(end,i)]

def harness(q):
    rec=slice_of(q,'    QtObject {\n        id: rec\n','    QtObject {\n        id: recorder\n')
    first=slice_of(q,'    property string firstWanted:', '    Timer {\n        interval:55')
    clock=slice_of(q,'    property int clockEpoch:', '    Timer {\n        interval:200;repeat:true;running:!!root.clockRequest')
    model=slice_of(q,'    QtObject {\n        id: recorder\n','        onPhaseChanged:')
    overlay=slice_of(q,'    RecordingOverlay {','    Timer {')
    return '''import QtQuick
import "FirstReceipt.js" as FirstReceipt
import "FileRequests.js" as FileRequests
Rectangle {
    id: root; width:1024; height:768; color:"black"
    property int publishedSourcePid:0
    property double publishedRawFrames:0
    property double profileAskedAt:0
    property var profileSelection:({find:function(p){return !!p}, selectedProfileId:"",durationSeconds:0})
    property var videoGallery:({visible:false})
    property bool settingsOpen:false
    property var modeTransition:({active:false,observe:function(v){}})
    property var bodyKeys:({startCommandPending:false})
    property var pendingRecordAfterExposure:null
    function reviewSix(v){}
    function checkPhocus(v){}
    function uiLog(k,d){}
    function feed(str){rec.apply(JSON.parse(str))}
    function push(text){FileRequests.set(text);root.readFirst()}
    function age(){root.firstProgressAt-=1600; root.readFirst()}
    readonly property string status: recordingOverlay.statusText
    readonly property int reportedFrames: recorder.frames
    readonly property string reportedPhase:rec.phase
''' + rec+model+'''
        property real shownSeconds:0
        property bool stopNeedsRetry:false
        property bool rtpConfirmedOff:true
        property bool previewError:false
    }
'''+first+clock+overlay+'}\n'

def unpack(folder):
    j=json.loads((folder/'manifest.json').read_text())
    p=folder/j['package']
    assert hashlib.sha256(p.read_bytes()).hexdigest()==j['sha256']
    with tarfile.open(p)as t:
        return {Path(k.name).name:t.extractfile(k).read().decode() for k in t if k.name.endswith(('.js','.qml'))}

def run(tmp,pack,fps):
    tokens={24:'GROUP13_MODE21C24_PRR_RESIDENT_V1',25:'GROUP13_MODE21C25_PRR_AF_V1',
            30:'GROUP13_MODE21D30_PRR_AF_V1',50:'GROUP13_MODE21G50_X2V_QA'}
    f=tmp/'main.qml'
    f.write_text(harness(pack['main.qml']))
    for name in ['FirstReceipt.js','RecordingOverlay.qml']:
        (tmp/name).write_text(pack[name])
    (tmp/'FileRequests.js').write_text('var text="";function set(s){text=s} function read(a,p,done){done(200,text)}')
    w=QQuickWidget()
    w.resize(1024,768)
    w.setSource(QUrl.fromLocalFile(str(f)))
    w.show();QTest.qWait(42)
    assert w.rootObject(),[e.toString()for e in w.errors()]
    r=w.rootObject()
    def read():
        QTest.qWait(23)
        return [w.grabFramebuffer().pixelColor(2,395).name(),r.property('status')]
    cases={}
    clip='/mnt/media_rw/ssd/X2V_RAW/.x2v-staging/X2V_PRR_20261217_082224'
    for i,test in enumerate(('normal','other-command','late','owner','usb','profile','no-write','stale','error','stop','late-error','wrong-clip')):
        rid='request-'+str(i+1)
        a=dict(schema=1,command_id=rid,mode='video',session='up',job_kind='rec',
            phase='starting',codec='prores_raw',backend_ready=True,usb_hold=False,fresh=True,
            uptime=100+i,source_pid=89,profile_id='raw_3920_2946_'+str(fps),frames=0)
        t=a['uptime']*1000
        r.feed(json.dumps(dict(a,phase='idle',command_id='prior',job_kind='')))
        r.feed(json.dumps(a))
        r.push(f'{rid} 89 3 {clip} {t} {t//1000}\n')
        v=dict(schema=1,state='recording',token=tokens[fps],
            guard=1,encoder_ready=1,codec='prores_raw',seq_ack=3,clip=clip,
            error=0,bytes=6051024,written=int(test!='no-write'),submitted=3,harvested=2,uptime_ms=t+498)
        r.push(json.dumps(v))
        initial=read()
        update=dict(a,phase='recording',job_kind='')
        update.update({'other-command':dict(command_id='x'),'owner':dict(source_pid=144),
            'usb':dict(usb_hold=True),'profile':dict(profile_id='raw_3920_2946_25' if fps!=25 else 'raw_3920_2946_30'),
            'stale':dict(fresh=False),'error':dict(phase='error'),'stop':dict(phase='finalizing')}.get(test,{}))
        r.feed(json.dumps(update))
        if test=='late':r.age()
        if test=='late-error':r.push(json.dumps(dict(v,error=5)))
        if test=='wrong-clip':r.push(json.dumps(dict(v,clip=clip+'_1')))
        middle=read()
        assert r.property('reportedFrames')==0 and r.property('reportedPhase')==update['phase']
        r.feed(json.dumps(dict(a,job_kind='',phase='recording',frames=2)))
        cases[test]=[initial,middle,read()]
    w.setSource(QUrl())
    return cases

if __name__=='__main__':
    app=QApplication([])
    p=OUT/sys.argv[1]/'release'
    doc={'scope':'Qt offscreen, real packaged logic. Synthetic interleavings, no camera or sensor control.',
         'sha256':json.loads((p/'manifest.json').read_text())['sha256']}
    for label,loc,rates in [('baseline',ROOT/'releases/x2v-20261216d2-field',(30,)),
                            ('candidate',p,(24,25,30,50))]:
        doc[label]={}
        for fps in rates:
            with tempfile.TemporaryDirectory(dir=F)as d:
                x=run(Path(d),unpack(loc),fps)
            print(label,fps,x['normal'],flush=True)
            red='#ed353d'
            for name,seq in x.items():
                assert (seq[0][0]==red)==(name!='no-write'),(name,seq)
                assert (seq[1][0]==red)==(label=='candidate' and name=='normal'),(name,seq)
                assert seq[2][0]==red
            assert x['stale'][1][0]=='#e7ab48'
            assert x['error'][1][1]=='录制失败'
            doc[label][fps]=x
    (p.parent/'tally.json').write_text(json.dumps(doc,ensure_ascii=False,indent=1))
