// No inference from "starting": prove ownership and first stored RAW bytes.
const fs=require('fs'), assert=require('assert'), vm=require('vm');
const r={}; vm.runInNewContext(fs.readFileSync(__dirname+'/FirstReceipt.js','utf-8'),r);
const clip='/mnt/media_rw/ssd/X2V_RAW/.x2v-staging/X2V_PRR_20261215_014000';
for (const [fps,token] of [[24,'GROUP13_MODE21C24_PRR_RESIDENT_V1'],[25,'GROUP13_MODE21C25_PRR_AF_V1'],[30,'GROUP13_MODE21D30_PRR_AF_V1']]){
  const id='1797269150840-92',pid=4888,profile='raw_3920_2946_'+fps;
  const text=id+' '+pid+' 3 '+clip+'\n';
  const p=r.ticket(text,id,pid);
  assert(p && !r.ticket(text.slice(0,-1),id,pid) && !r.ticket(text,id,pid+1) && !r.ticket(text,id+'0',pid));
  assert(!r.ticket(text.replace('.x2v-staging','..'),id,pid));
  const data={guard:1,encoder_ready:1,token,state:'recording',seq_ack:3,codec:'prores_raw',clip,
            schema:1,bytes:5173123,written:1,submitted:3,harvested:2,error:0,uptime_ms:111200};
  const go=(v={},key=id,owner=pid,rate=profile)=>r.validate(p,{...data,...v},key,owner,rate,111);
  assert.strictEqual(go(),1);
  for(const bad of [{state:'idle'},{state:'finalizing'},{seq_ack:2},{clip:clip+'_1'},{token:''},
        {bytes:0},{written:0},{error:1},{guard:0},{encoder_ready:0},{uptime_ms:107900},
        {submitted:0},{harvested:undefined},{codec:'h264'},{written:0.5}])assert(!go(bad));
  assert(!go({},'stale')&&!go({},id,pid-1)&&!go({},id,pid,'dng'));
}
console.log('PASS 3 profiles: matching first write only; stale, wrong owner, incomplete, failed and no-byte receipts refused')
