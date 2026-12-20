"""Offline Qt, real C9 QML in isolated fixtures. No external player transport."""
import json,sys,tempfile,time
from pathlib import Path
from fixtures import OUT, REC, raw, patch, guard, pins, PAIR, sha

sys.path.insert(0,str(REC/'audit-hdr/stream/motion/c8'))
import test_hold as h
from test_hold import wait, step, qt

def prepare(folder, candidate):
    src=patch if candidate else raw
    packets,_=h.stage(folder,src,True)
    path=folder/'Harness.qml'
    main=src['main.qml'].decode()
    q=path.read_text()
    def sub(before,after):
        nonlocal q
        q=guard.one(q,before,after)
    sub('    property var receipts:[]',
        '''    property var receipts:[]
    onSharedChanged: {
        observe("high",shared);
        if (shared && pageLoaded && isOwned) trialConflict=true;
    }
    property bool readback:true
    readonly property string version: lane.view ? lane.view.landedUrl : ""
    readonly property bool readyLut: !!lane.view && lane.view.tableReady
    readonly property int held: Object.keys(producer.hdrOwned).length
    readonly property int lastSeen: producer.lastGeneration
    readonly property bool enabled: producer.motionEnabled
    readonly property bool runningTransfer: !!lane.view && lane.view.handoverActive
    readonly property string name: producer.activeSource
    readonly property string inFront: lane.view && lane.view.front ? lane.view.front.packet.source : ""
    function stats(){return JSON.stringify(lane.view.stats());}
    function nextClip(){return sessionModel.openAdjacent(1);}
    function statusHead(n){Constants.panelHeadRoom=n;}
    function lut(url){Constants.hdrFullsizeLut=url;}
    ''')
    p=folder/'C2Surface.qml'
    p.write_text(guard.one(p.read_text(),'    id: surface',
        '    id: surface\n    readonly property bool handoverActive: handover.running'))
    sub('        motionEnabled:true','        motionEnabled:win.trial')
    sub('title:"Fixture",thumbnail:"",duration:5}]',
        'title:"Fixture",thumbnail:"",duration:5},{id:"two",source:"two.mov",title:"Second",thumbnail:"",duration:5}]')
    body=main.split('        diagnostic: (root.hdrReadback)\n',1)[1].split('        allowed: (recorder.videoMode',1)[0]
    sub('        active:win.trial','        active:win.trial\n        diagnostic:win.readback\n'+
        body.replace('root.hdrTrial','win.trial').replace('root.hdrReadback','win.readback'))
    path.write_text(q)
    for idx in range(1,17):
        for tag in ('gain','base'):
            content=(folder/f'motion/{tag}-{idx}.ppm').read_bytes()
            assert content.startswith(b'P6\n486 364\n255\n')
            assert sha(content[15:])==REFERENCES[idx-1][tag], (idx,tag)
    return packets


REFERENCES=json.loads((PAIR/'pressure.json').read_text())['frames']
assert REFERENCES[0]['clip']=='174240' and REFERENCES[0]['seq']==0


class Player:
    def __init__(self,folder,packets):
        h.EVENTS.clear();h.EDGES.clear();h.WARNINGS.clear();qt.WARN.clear()
        self.folder=folder
        self.packets=packets
        self.engine=h.base.QQmlApplicationEngine()
        self.engine.addImportPath(str(folder))
        self.engine.addImageProvider('lutstore',h.Delayed())
        self.engine.load(h.base.QUrl.fromLocalFile(str(folder/'Harness.qml')))
        assert self.engine.rootObjects(),qt.WARN
        self.w=self.engine.rootObjects()[0]
        self.v=self.w.property
        wait(lambda:self.w.isVisible())
        self.w.setProperty('requestPhoto',True)
        wait(lambda:self.v('pageLoaded'))
        self.expected=[]

    def begin(self,armed=True):
        if armed:self.w.setProperty('trial',True)
        assert self.w.start()
        self.state(0)

    def state(self,n,phase='playing',still=False,name='test.mov'):
        msg=dict(source=name,generation=100+n,phase=phase,position=.6,duration=5,seekable=True)
        if still:msg.update(index=self.packets[n-1]['frameIndex'],hdrSerial=n)
        self.w.feedState(json.dumps(msg))

    def send(self,n,kind=1,name='test.mov',frame=None):
        self.w.serial(f'{n+100}\n{name}\nM{kind} {n} {frame if frame is not None else 148+n}\n')

    def landed(self,n):
        wait(lambda:self.v('layerVisible') and self.v('landed')==n)

    def back(self):
        wait(lambda:self.v('released') and not self.v('shared') and self.v('pageLoaded'),2100)
        wait(lambda:self.v('held')==0)
        assert not self.v('layerVisible') and not self.v('inFront')

    def stats(self):
        return json.loads(self.w.stats())

    def arr(self,k):
        return self.v(k).toVariant()

    def finish(self,expected):
        if self.v('name'): assert self.w.stop()
        self.back()
        step(35)
        commands=[c.strip().split()[0] for c in self.arr('commands')]
        acks=self.arr('acks')
        assert sorted(acks)==sorted(expected), (acks,expected)
        assert not self.v('trialConflict') and not h.WARNINGS, h.WARNINGS
        report=dict(acks=acks,commands=commands,epochs=self.v('epoch'),
            high=[bool(v) for t,k,v in h.EDGES if k=='high'],
            overlay=[bool(v) for t,k,v in h.EDGES if k=='showing'],
            events=[(x['t'],x['event']) for x in h.EVENTS if 't' in x and 'event' in x and
                x['event'] not in ('change','present','pending-pause','retired')],
            edges=h.EDGES.copy(),warnings=qt.WARN.copy())
        self.w.close()
        self.engine.deleteLater()
        qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)
        return report

def app():
    gui=h.QGuiApplication([])
    assert gui.platformName()=='offscreen'
    qt.qInstallMessageHandler(h.message)
    return gui

