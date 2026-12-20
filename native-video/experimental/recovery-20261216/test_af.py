from test_switch import read,STAGE
import af,subprocess,json,re
from pathlib import Path
root=STAGE/'z8'
names=' '.join(p.read_text()for p in root.glob('*.qml') if p.name!='main.qml')
def check(js,main,want):
    keys=list(dict.fromkeys(re.findall(r'FileRequests\.(?:read|write)\("([^"]+)"',names+main)))
    test="""const assert=require('assert');
class XMLHttpRequest{open(){}send(){this.readyState=4;this.status=0;this.responseText="";this.onreadystatechange()}}
"""+js.removeprefix('.pragma library')+'\nconst keys='+json.dumps(keys)+""";
let fails=[];
for(const key of keys)try{read(key,"file:///stub",()=>{})}catch(e){fails.push(key)}
console.log(keys.length,stats().allocated,fails);
assert.strictEqual(fails.length,"""+str(want)+""");
if(!fails.length){
  for(let j=0;j<200;j++)for(const key of keys)read(key,"file:///stub",()=>{});
  assert.strictEqual(stats().allocated,keys.length);
  assert.strictEqual(stats().busy,0);
  assert.throws(()=>read("unregistered","",()=>{}));
}
"""
    subprocess.run(['node'],input=test,text=True,check=True)
check(read('FileRequests.js'),read('main.qml'),3)
main=af.main(read('main.qml'))
check(af.requests(read('FileRequests.js'),names+main),main,0)
subprocess.run(['node'],text=True,check=True,input=af.controller(read('TouchTrackingController.js'))+"""
const assert=require('assert');
let c={video:true,sourceValid:true,epoch:"now",servicePid:9,manual:false,focusMode:4,preferenceReady:true,
    settingsOwned:false,inSession:false,afRunning:false,afCommandBusy:false,touchTracking:false,
    arbitraryTracking:false,focusPoint:50,rawFrameCount:100};
let a=quietReturn(null,c,0),live={...c,rawFrameCount:140};
assert(!a.ready && quietReturn(a,live,1400).ready);
for(let k of Object.keys(c)) {
 let next={...live};delete next[k];assert(!quietReturn(a,next,1400));
}
for(let x of [{manual:true},{touchTracking:true},{arbitraryTracking:true},{focusMode:8},{servicePid:10},
    {afRunning:true},{afCommandBusy:true},{sourceValid:false},{focusPoint:0x40000000},{epoch:"gone"},
    {rawFrameCount:100},{rawFrameCount:97},{preferenceReady:false},{inSession:true}])
    assert(!(quietReturn(a,{...live,...x},1400)||{}).ready);
assert(!quietReturn(a,live,2400).ready && !quietReturn(a,live,500).ready);
console.log("PASS ordinary AF recovery: 1 positive, missing and changed states rejected");
""")
