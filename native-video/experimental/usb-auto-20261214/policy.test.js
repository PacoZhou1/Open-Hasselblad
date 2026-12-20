const assert=require("node:assert/strict"), vm=require("node:vm"), fs=require("node:fs");
const context={};
vm.runInNewContext(fs.readFileSync(__dirname+"/UsbPolicy.js","utf8"),context);
const next=context.advance;
const ready={connected:true,visible:true,known:true,enabled:true,now:100,storageReady:true,
    conflict:false,busy:false,lent:false,liveReceipt:true};
const fresh={begin:0,done:false,accept:false};
function fire(s={},p=fresh){return next(p,{...ready,...s})}
const ok=fire();
assert(ok.accept);
assert(!fire({},ok).accept);
assert(fire({},fire({connected:false},ok)).accept);
for (let bad of [{enabled:false},{busy:true},{conflict:true},{lent:true}]) {
    const r=fire(bad);
    assert(!r.accept&&!fire({},r).accept);
}
for(let waiting of [{known:false},{visible:false},{storageReady:false},{liveReceipt:false}]){
    const r=fire(waiting);
    assert(!r.accept&&fire({now:250},r).accept);
    assert(!fire({now:3700},r).accept);
    assert(!fire({now:90},r).accept);
}
console.log("PASS single acknowledgement; reconnect, disabled, busy, storage, stale and clock rollback")
