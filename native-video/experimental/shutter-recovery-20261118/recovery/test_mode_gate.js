const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const here=__dirname,root=path.resolve(here,'../../../..');
const gate={};vm.createContext(gate);vm.runInContext(fs.readFileSync(path.join(here,'candidate/ModeTransitionGate.js'),'utf8').replace('.pragma library',''),gate);
const observed=JSON.parse(fs.readFileSync(path.join(root,'local-verification/shutter-black-screen-20261118-132807/recovery-after.json'),'utf8'));
const seenBefore=JSON.parse(fs.readFileSync(path.join(root,'local-verification/shutter-black-screen-20261118-132807/recovery-before.json'),'utf8'));
let checks=[];function test(name,fn){fn();checks.push(name);}
const photo={...observed,command_id:'ack',phase:'idle'};
const video={...seenBefore,command_id:'ack',raw_total:100};
function acked(){let r=gate.begin('video','ack',1000);assert(!gate.step(r,video,true).ready);return r;}
test('unacknowledged authoritative old photo cannot cancel local request',()=>{let r=gate.begin('video','new',0);assert.equal(gate.step(r,photo,true).reason,'awaiting_ack');assert(!r.acknowledged);});
for(const [name,override,fresh] of [
 ['stale caller',{},false],['snapshot stale',{fresh:false},true],['missing freshness',{fresh:undefined},true],['wrong schema',{schema:2},true],
 ['exit still running',{job_kind:'exit',phase:'exiting'},true],['photo restore incomplete',{photo_ready:false},true],['old source still alive',{source_pid:5670},true],
 ['session not down',{session:'up'},true],['backend still ready',{backend_ready:true},true],['still exiting',{phase:'exiting'},true],['still entering',{phase:'entering'},true],['missing job fence',{job_kind:undefined},true]]){
 test(name+' does not retarget',()=>{let r=acked();let x=gate.step(r,{...photo,...override},fresh);assert(!x.ready);assert(!x.target);});
}
test('observed photo snapshot ends acknowledged old video transition',()=>{let r=gate.begin('video',seenBefore.command_id,0);gate.step(r,seenBefore,true);let x=gate.step(r,observed,true);assert(x.ready);assert.equal(x.target,'photo');assert.equal(x.reason,'photo_recovered');});
test('stable recovery error is visible and unchanged',()=>{let r=acked();let s={...photo,phase:'error',detail:'视频源异常退出，请确认拍照取景后再进入视频'};let before=JSON.stringify(s);let x=gate.step(r,s,true);assert(x.ready);assert.equal(x.target,'photo');assert.equal(JSON.stringify(s),before);});
test('unrestored real error cannot become ready video',()=>{let r=acked();let x=gate.step(r,{...video,raw_total:101,phase:'error',detail:'write failure'},true);assert(!x.ready);assert.equal(x.reason,'error');});
test('normal photo respects ACK and complete source fence',()=>{let r=gate.begin('photo','new',0);assert(!gate.step(r,photo,true).ready);assert(gate.step(r,{...photo,command_id:'new'},true).ready);});
test('normal video first and unchanged frame remain pending; next frame ready',()=>{let r=gate.begin('video','ack',0);assert(!gate.step(r,video,true).ready);assert(!gate.step(r,video,true).ready);assert(!gate.step(r,{...video,raw_total:99},true).ready);assert(gate.step(r,{...video,raw_total:101},true).ready);});
test('new sourcePID requires its own advancing frame',()=>{let r=acked();assert(!gate.step(r,{...video,source_pid:9000,raw_total:1},true).ready);assert(gate.step(r,{...video,source_pid:9000,raw_total:2},true).ready);});
// Exercise the actual modified main.qml observe() body, not a copied JS model.
const main=fs.readFileSync(path.join(here,'candidate/main.qml'),'utf8');
const source=main.match(/        function observe\(v\) \{[\s\S]*?\n        \}/)[0].trim();
function observer(){const c={active:true,targetMode:'video',request:acked(),beganAt:0,ModeTransitionGate:gate,rec:{fresh:true,phase:'error',detail:'keep real failure'},logs:[],contextWrites:0};c.root={uiLog:(e,d)=>c.logs.push({e,d}),writeAfContext:()=>c.contextWrites++};c.begin=(target,id)=>{c.active=true;c.targetMode=target;c.request=gate.begin(target,id,0)};vm.createContext(c);vm.runInContext(source,c);return c;}
test('real QML observe retargets only once stable and preserves rec error/detail',()=>{let c=observer();c.observe({...photo,job_kind:'exit',photo_ready:false,phase:'exiting'});assert(c.active);assert.equal(c.targetMode,'video');c.observe({...photo,phase:'error',detail:'native died'});assert(!c.active);assert.equal(c.targetMode,'photo');assert.equal(c.request,null);assert.equal(c.rec.phase,'error');assert.equal(c.rec.detail,'keep real failure');assert.equal(c.logs.at(-1).d.target,'photo');assert.equal(c.logs.at(-1).d.reason,'photo_recovered');});
test('real QML observe does not reveal unacknowledged old photo',()=>{let c=observer();c.request=gate.begin('video','new',0);c.observe(photo);assert(c.active);assert.equal(c.targetMode,'video');assert.equal(c.logs.length,0);});
test('real QML observe ignores stale stable photo',()=>{let c=observer();c.rec.fresh=false;c.observe(photo);assert(c.active);assert.equal(c.targetMode,'video');});
test('real QML normal observed entry and frame ACK still finish',()=>{let c=observer();c.active=false;c.request=null;c.observe({...video,job_kind:'enter',phase:'entering'});assert(c.active);c.observe(video);assert(c.active);c.observe({...video,raw_total:101});assert(!c.active);assert.equal(c.targetMode,'video');});
test('real QML stale observed job cannot invent an acknowledged transition',()=>{let c=observer();c.active=false;c.request=null;c.rec.fresh=false;c.observe({...video,job_kind:'exit',phase:'exiting'});assert(!c.active);assert.equal(c.request,null);});
const r={status:'PASS',host_only:true,device_operations:false,count:checks.length,checks};fs.writeFileSync(path.join(here,'gate-test-results.json'),JSON.stringify(r,null,2)+'\n');console.log(JSON.stringify(r));
