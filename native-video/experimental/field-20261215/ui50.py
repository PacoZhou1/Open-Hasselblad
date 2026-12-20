"""Bench-only G50 telemetry overlay. Not exported to the field menu or saved preferences."""
from ui_stage import one,Path,ROOT,WORK,P,M,HERE
import tarfile,json,subprocess,hashlib,os,sys,tempfile
ID='raw_3920_2946_50'
TOKEN='GROUP13_MODE21G50_X2V_QA'
def transform_profiles(s):
    # Backend-only lookup. Not part of profiles, formats or fpsList. An
    # intent from the UI cannot start a new 50p session.
    line=next(l for l in s.splitlines()if 'id: "raw_3920_2946_30"' in l)
    field=line.strip().rstrip(',').replace('_30"', '_50"').replace('fps: 30','fps: 50').replace('available: true','available: false')
    assert ID in field and 'fps: 50,' in field and 'available: false' in field
    return one(s,'    function find(id) {','''    readonly property var runningTrial: ('''+field+''')
    function find(id) {
        if(id===runningTrial.id)return runningTrial''')
def transform_main(s):
    return one(s,'rec.profileId === "raw_3920_2946_30" ? 30 : 0',
           'rec.profileId === "raw_3920_2946_30" ? 30 : rec.profileId === "raw_3920_2946_50" ? 50 : 0')
def transform_clock(s):
    anchor='    if (profile==="raw_3920_2946_30"'
    s=one(s,anchor,'    if (profile==="raw_3920_2946_50" && v.token==="GROUP13_MODE21G50_X2V_QA") return v.written\n'+anchor)
    s=one(s,'    return p==="raw_3920_2946_30"', '    return p==="raw_3920_2946_50" ? 50 : p==="raw_3920_2946_30"')
    return one(s,'    if ((rate===30', '    if ((rate===50 && r.token==="GROUP13_MODE21G50_X2V_QA") ||\n        (rate===30')
def test_clock(source):
    script=source+'''
const assert=require("assert");
const tokens={24:"GROUP13_MODE21C24_PRR_RESIDENT_V1",25:"GROUP13_MODE21C25_PRR_AF_V1",30:"GROUP13_MODE21D30_PRR_AF_V1",50:"GROUP13_MODE21G50_X2V_QA"};
const clip="/mnt/media_rw/ssd/X2V_RAW/.x2v-staging/X2V_PRR_20261215_210415";
const key=ticket("sample 127 3 "+clip+" 1000 223\\n","sample",127);
assert(key);
for (const f of [24,25,30,50]){
    const profile="raw_3920_2946_"+f;
    assert.strictEqual(rateFor(profile),f);
    for (const live of [24,25,30,50]){
        const v={clip,token:tokens[live],codec:"prores_raw",guard:1,schema:1,state:"recording",encoder_ready:1,
                 error:0,seq_ack:3,written:f,submitted:f+1,harvested:f,bytes:2097152,uptime_ms:2001};
        assert.strictEqual(validate(key,v,"sample",127,profile,224,0),f===live?f:0);
        assert.strictEqual(clockCount(key,v,f,null),f===live?f:0);
        for (const changed of [{guard:0},{error:1},{clip:"other"},{seq_ack:9},{bytes:0},{written:0}]){
            const bad={...v,...changed};
            assert(!validate(key,bad,"sample",127,profile,224,0));
            assert(!clockCount(key,bad,f,null));
        }
    }
}
assert.strictEqual(rateFor("raw_3920_2946_60"),0);
'''
    subprocess.run(['node'],input=script,check=True,text=True)
def test_qml(path):
    os.environ['QT_QPA_PLATFORM']='offscreen'
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent,QQmlEngine
    from PySide6.QtGui import QGuiApplication
    app=QGuiApplication([])
    engine=QQmlEngine()
    unit=QQmlComponent(engine)
    unit.setData(b'''import QtQuick
RecordingProfiles {
    id:p
    function visibleRates(){
        return p.fpsList("ProRes RAW HQ").map(function(m){return m.fps}).join(",")
    }
    function selectTrial(){
        return p.select("raw_3920_2946_50")
    }
    function choose50(){return p.selectFps(50)}
    function enter(rate){
        var key="raw_3920_2946_"+rate
        selectedProfileId=key
        backendReady=true
        backendProfileId=key
        return canRecord && selected.fps===rate
    }
}''',QUrl.fromLocalFile(str(path/'UiCase.qml')))
    o=unit.create()
    assert o is not None,unit.errorString()
    assert o.visibleRates()=='24,25,30',o.visibleRates()
    assert not o.selectTrial() and not o.choose50()
    for rate in (30,50,24,25):
        assert o.enter(rate),rate
        assert str(rate)+' fps' in o.property('driveLine')
        assert not o.choose50() and not o.selectTrial()
        o.setProperty('backendReady',False)
        assert not o.property('canRecord')
        o.setProperty('backendReady',True)
        o.setProperty('backendProfileId','')
        assert not o.property('canRecord')
    assert not o.enter(60)
def run():
    v='20261215z8'
    p=WORK.parent/v/'release'
    meta=json.loads((p/'manifest.json').read_text())
    package=p/meta['package']
    assert hashlib.sha256(package.read_bytes()).hexdigest()==meta['sha256']
    folder=WORK/'50/ui-only'
    folder.mkdir(exist_ok=True)
    evidence={'source':meta['sha256'],'submitted_to_camera':False,'menu':[24,25,30],'temporary_recognized':50,'files':{}}
    with tarfile.open(package) as t:
        for file,edit in [('main.qml',transform_main),('RecordingProfiles.qml',transform_profiles),('FirstReceipt.js',transform_clock)]:
            raw=t.extractfile(next(k for k in t.getnames()if k.endswith('/'+file))).read()
            assert ID.encode() not in raw and TOKEN.encode() not in raw
            out=folder/file
            out.write_text(edit(raw.decode()))
            evidence['files'][file]=hashlib.sha256(out.read_bytes()).hexdigest()
            if file.endswith('.qml'):
                subprocess.run([ROOT/'.venv/bin/pyside6-qmlformat',out],check=True,stdout=subprocess.DEVNULL)
            else:test_clock(out.read_text())
    test_qml(folder)
    (folder/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print("PASS clock + QML, visible 24/25/30; 50 only from running probe")
if __name__=='__main__':run()
