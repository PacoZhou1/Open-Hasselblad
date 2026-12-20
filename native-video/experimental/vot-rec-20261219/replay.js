// Replay a real recording transition without driving the lens or creating files.
const assert = require('node:assert/strict'), vm = require('node:vm');
const f=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
function ctrl(src){ const o=vm.createContext({});vm.runInContext(src,o);return o; }
const cur=ctrl(f.current), old=ctrl(f.original);
const sample=f.pre;
const last=f.end;
const base={enabled:true,video:true,sharedMl:true,sameSource:true,clipBusy:true,context:"viewfinder",
    manual:false,focusMode:4,focusArea:2,objectDetection:0,focusPoint:sample.focusPoint,
    touchTracking:true,arbitraryTracking:true,settingsOwned:true,preferenceReady:true,
    epoch:sample.native.epoch,servicePid:sample.sourcePid,sourceSeq:sample.native.sourceSeq,nativeSeedSeq:sample.native.nativeSeedSeq,
    inSession:true,afRunning:true,sourceValid:false,age:f.age,backendReady:false,mlRunning:false,workerActive:false};
const tick={type:'tick'}, now=f.now;
assert.equal(old.step(sample.lease,tick,base,now).state.reason,'source_unavailable');
const defer=cur.step(sample.lease,tick,base,now);
assert.equal(defer.state.phase,'af_wait');
assert.equal(defer.effects.length,0);
const fresh={...base,age:0,sourceValid:true,backendReady:true,mlRunning:true,workerActive:true,sourceSeq:last.sourceSeq};
function resume(r,ctx=fresh){return cur.step(defer.state,{type:'receipt',receipt:r},ctx,last.observedAt+1)}
const lock=resume(last.result);
assert.equal(lock.state.phase,'locked');assert.equal(lock.state.token,sample.lease.token);
assert.equal(lock.state.lastSeq,last.sourceSeq);
assert.equal(lock.state.targetId,sample.lease.targetId);assert.equal(lock.effects.length,0);
for (const edit of [{lost:true},{targetId:last.result.targetId+1},{tracked:false}]){
    const lost=resume({...last.result,...edit});
    assert.equal(lost.state.phase,'releasing');assert.equal(lost.state.targetId,-1);
    assert.equal(lost.effects.filter(e=>e.type==='stop_af').length,1);
}
for(const edit of [{manual:true},{enabled:false},{sharedMl:false},{video:false},{context:'navigation'},
    {inSession:false},{sameSource:false},{epoch:'another'},{objectDetection:1},{clipBusy:false},
    {age:1600},{sourceValid:true},{settingsOwned:false}]){
    const q=cur.step(sample.lease,tick,{...base,...edit},now);
    assert(!q.state.clipWait,JSON.stringify(edit));
}
const expired=cur.step(defer.state,tick,base,sample.lease.receiptAt+1600);
assert.equal(expired.state.phase,'idle');assert(expired.effects.some(e=>e.type==='recovery_required'));
assert(!cur.step(sample.lease,{type:'cancel'},base,now).state.clipWait);
console.log('A7: source_unavailable; candidate: same target and token, frame',lock.state.lastSeq,'; boundaries passed');
