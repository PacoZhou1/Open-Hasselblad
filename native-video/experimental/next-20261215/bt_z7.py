"""Separate local integration exercise. Never inject into the Z7 package."""
from exercise_boot import extract,configure,OUT,ROOT,BT,one,read,sha
from pathlib import Path
import json,tempfile,subprocess
def modify(d):
    f=d/'main.qml'
    src=f.read_text()
    addon=one((BT/'return.inc.qml').read_text(),'var away = modeTransition.active',
              'var away = rec.fresh !== true || root.isUsbQuestion || modeTransition.active')
    for key,new in [('import "FirstReceipt.js" as FirstReceipt','import "BtReturn.js" as BtReturn\n'),
                    ('    property string lastStockState:',addon),
                    ('            root.lastStockState = s;', '            root.observeBtPage(root.lastStockState, s);\n')]:
        src=one(src,key,new+key)
    f.write_text(src)
    assert 'videoShutterOverride !== 0 && rec.fresh &&' in src
    (d/'BtReturn.js').write_bytes((BT/'BtReturn.js').read_bytes())
    subprocess.run([ROOT/'.venv/bin/pyside6-qmlformat',f],check=True,stdout=subprocess.DEVNULL)
    subprocess.run(['node',ROOT/'native-video/product/verify_keys.js',d],check=True)
    cases=one((BT/'exercise.js').read_text(),"rec:{phase,","isUsbQuestion:false,rec:{fresh:true,phase,")
    cases=one(cases,'      x=>x.c.cmdCount++,','''      x=>x.c.rec.fresh=false,x=>x.c.isUsbQuestion=true,
      x=>x.c.recorder.stopNeedsRetry=true,x=>x.c.pendingRecordAfterExposure={},
      x=>x.c.FocusProxy.Gui.popup_state=1,x=>x.c.guardWritable=false,
      x=>x.c.cmdCount++,''')
    cases=one(cases,'    for (const before of', '''    for(const prop of ["rec","usb"]) {
        const v=fixture(f)
        if(prop==="rec")v.c.rec.fresh=false
        else v.c.isUsbQuestion=true
        v.go("bt_connection_request")
        v.c.rec.fresh=true; v.c.isUsbQuestion=false
        v.go("control_screen",delay);v.tick(150);v.check(0)
    }
    for (const before of''')
    (d/'exercise.js').write_text(cases)
    return sha(f.read_bytes())

def run():
    configure()
    events=read(ROOT/'local-verification/recording-incident-20261215/y/pending-ui.json')['events']
    prev,modal,exit=[e for e in events if e['e']=='stock_state'][-3:]
    assert [e['d']['state'] for e in (prev,modal,exit)]==['liveview','bt_connection_request','control_screen']
    delay=exit['t']-modal['t']
    with tempfile.TemporaryDirectory()as td:
        d=Path(td)
        extract(d)
        h=modify(d)
        data=json.loads(subprocess.check_output(['node',d/'exercise.js',d,str(delay)]))
        assert data==dict(attempts=114,oneLiveViewRequest=6,noAction=108)
        data.update(parent=read(OUT/'release/manifest.json')['sha256'],trial=h,stock_delay_ms=delay,
                   scope='Simulated against extracted Z7 only. Not included in Z7.')
        print(data)
        (OUT/'bt-host.json').write_text(json.dumps(data,indent=2)+'\n')
if __name__=='__main__':run()
