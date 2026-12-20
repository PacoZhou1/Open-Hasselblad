"""Replay real saved D2 histograms; inspect Qt-rendered columns and light colors."""
import json
import math
from PySide6.QtTest import QTest
from bundle import D2, digest
from touch import finger, view


def scene(main):
    props=main[main.index('    property bool rawHistogramEnabled:'):main.index('    readonly property var exposureLiveModel:')]
    bindings=main[main.index('        histogramData: root.rawExposureHistogram'):main.index('        avoidRects: {',main.index('    ExposureAssistOverlay {'))]
    return '''import QtQuick
import "ExposureAssistData.js" as ExposureAssistData
Rectangle {
    id: root; width:1024; height:768; color:"#404040"
    property int publishedSourcePid: 0
    property var recorder: ({videoMode:true})
    property var rec: ({session:"up"})
''' + props + '''
    function push(text,now,reset) {
        var frame=JSON.parse(text)
        if (reset) { publishedSourcePid=frame.pid;resetRawExposure() }
        rawExposureNow=now;
        acceptRawExposureFrame(frame,publishedSourcePid,rawExposureGeneration)
    }
    function check() {return JSON.stringify({valid:rawExposureStatus.valid,seq:rawExposureFrame ? rawExposureFrame.sequence : 0,
                                            axis:rawExposureStatus.histogramAxis})}
    property int px: panel.panelX
    property int py: panel.panelY
    function blockPanel() {panel.avoidRects=[Qt.rect(panel.panelX,panel.panelY,224,80)]}
    function canPlace() {return panel.placementValid && panel.validAt(panel.panelX,panel.panelY)}
    function massTest() {
        var worst=0;
        for (var i=0;i<257;i++) {
            var data=new Array(256).fill(0);
            data[Math.min(i,255)]=44408;
            var clip=i===256 ? 4167 : 0;
            var converted=ExposureAssistData.softLogBins(data,clip).mass;
            if (converted.length!==256 || converted[0]!==data[0] || converted[255]!==clip ||
                converted.some(v=>!isFinite(v)||v<0)) return -1;
            worst=Math.max(worst,Math.abs(converted.reduce((a,b)=>a+b,0)-44408));
        }
        return worst;
    }
    ExposureAssistOverlay {
        id:panel;anchors.fill:parent
''' + bindings + '''
    }
}'''


def run(files,tmp,proof):
    for name in ('ExposureAssistOverlay.qml','ExposureAssistData.js'):
        (tmp/name).write_text(files[name])
    win,r=view(tmp,'HistTest.qml',scene(files['main.qml']))
    r.setProperty('rawHistogramEnabled',True)
    rows={}
    def snap(key,h,low,high,valid=True,reset=True,offset=0):
        r.push(json.dumps(h),h['epoch_ms']+offset,reset)
        QTest.qWait(42)
        img=win.grabWindow().copy(r.property('px'),r.property('py'),224,80)
        def edge(x):
            return sum(img.pixelColor(x,8+y).red()>120 for y in range(48))
        def lights(x):
            return ''.join(k for i,(k,c) in enumerate(zip('RGB',['#ff5b5b','#66db96','#75aeff'])) if img.pixelColor(x,22+i*18).name()==c)
        row=dict(low=lights(19),high=lights(205),left_px=edge(32),right_px=edge(191),
                 inside_left=edge(33),inside_right=edge(190),**json.loads(r.check()))
        rows[key]=row
        if key in ('restart-30','sat_R','dark_B','one','gray','stale','bin254','bin255','mixed','all_white'):
            assert img.save(str(proof/(key+'.png')))
        assert (row['low'],row['high'],row['valid'])==(low,high,valid),(key,row)
        return row
    for path in sorted(D2.glob('*/hist.json')):
        saved=json.loads(path.read_bytes())
        row=snap(path.parent.name,saved,'RGB','')
        row['sha256']=digest(path.read_bytes())
        assert row['left_px'] and not row['right_px']
    base=json.loads((D2/'restart-30/hist.json').read_bytes())
    n=base['sample_count']
    def make(dark=None,clip=None,mid=100):
        dark=dark or [0]*3
        clip=clip or [0]*3
        bins=[0]*256
        bins[0]=sum(dark)
        bins[-1]=sum(clip)
        bins[mid]+=sum(n)-sum(dark)-sum(clip)
        return dict(base,raw_mass=bins,floor_count=dark,clipped_count=clip)
    mid=snap('gray',make(),'','')
    assert not (mid['left_px'] or mid['right_px'])
    tail=snap('one',make([1,0,0],[0,0,1]),'','')
    assert tail['left_px'] and tail['right_px']
    split=mid['axis']=='raw_edges_log2_16'
    error=r.massTest() if split else None
    if split: assert 0<=error<1e-7
    for index in (1, 250, 251, 252, 253, 254, 255):
        near=snap('bin'+str(index),make(mid=index),'','')
        if split:
            assert not near['left_px'] and not near['right_px']
            if index==1: assert near['inside_left']
            if index>=254: assert near['inside_right']
    mixed=snap('mixed',make(clip=[1,0,0],mid=255),'','')
    if split: assert 0<mixed['right_px']<mixed['inside_right']
    for i,k in enumerate('RGB'):
        low=[0]*3;low[i]=math.ceil(n[i]/100)
        high=[0]*3;high[i]=math.ceil(n[i]/1000)
        assert snap('sat_'+k,make(clip=high),'',k)['right_px']>0
        assert snap('dark_'+k,make(dark=low),k,'')['left_px']>0
        low[i]-=1;high[i]-=1
        snap('below_'+k,make(low,high),'','')
    dark=snap('all_dark',make(dark=n),'RGB','')
    white=snap('all_white',make(clip=n),'','RGB')
    if split: assert not dark['inside_left'] and not white['inside_right']
    snap('fresh_edge',base,'RGB','',offset=1500)
    stale=snap('stale',base,'','',False,False,1501)
    assert not stale['left_px'] and not stale['right_px']
    snap('bad_mass',dict(base,raw_mass=[0]*256),'','',False)
    snap('bad_floor',dict(base,floor_count=[1,1,1]),'','',False)
    snap('bad_clip',dict(base,clipped_count=[1,1,1]),'','',False)
    snap('current',base,'RGB','')
    for key,raw in [('foreign',dict(make(),pid=1)),
                    ('old_sequence',dict(make(),sequence=base['sequence']-1)),
                    ('old_ts',dict(make(),source_ts_us=base['source_ts_us']-1))]:
        assert snap(key,raw,'RGB','',reset=False)['seq']==base['sequence']
    # Keep the actual source alive while exercising the same panel via QTouchEvent.
    send=finger(win)
    def pos(): return [r.property('px'),r.property('py')]
    start=pos()
    def drag(where,hold):
        x,y=pos()
        send('press',x+95,y+40)
        if hold: QTest.qWait(460)
        for step in range(1,7):
            send('move',round(x+95+(where[0]-x-95)*step/6),round(y+40+(where[1]-y-40)*step/6))
        send('release',*where)
        QTest.qWait(120)
        return pos()
    short=drag((460,290),False)
    long=drag((905,65),True)
    assert short==start and long!=start and r.canPlace(),(start,short,long)
    r.blockPanel();QTest.qWait(180)
    avoided=pos()
    assert avoided!=long and r.canPlace(),(long,avoided)
    win.close()
    return dict(rendered=rows,max_count_error_257_cases=error,
                touch=dict(start=start,short=short,held=long,avoided=avoided))
