// Host replay: real UI timing / actual 30p source arrival times. Disk and
// supervisor samples during the blind interval are explicitly synthesized.
const fs=require("fs"),vm=require("vm"),assert=require("assert"),cp=require("child_process")
const base=process.argv[2]
const build=process.argv[3]||'u'
assert(/^[uvwxyz]$/.test(build))
function file(k){return fs.readFileSync(base+'/'+k,'utf8')}
const read=k=>JSON.parse(file('t/body/'+k))
const manifest=JSON.parse(file(build+'/release/manifest.json'))
const member=Object.keys(manifest.files).find(k=>k.endsWith('/FirstReceipt.js'))
const api={}
vm.runInNewContext(cp.execFileSync("tar",["xfO",base+"/"+build+"/release/"+manifest.package,"payload"+member],{encoding:"utf8"}),api)
const events=read('screen.json').events
const badge=events.find(e=>e.e==='badge' && e.d.text==='录制状态失联')
const resume=events.find(e=>e.t>badge.t&&e.e==='fresh'&&e.d.fresh)
const req=events.find(e=>e.e==='first_raw_frame')
const flow=file('t/body/frames.jsonl').trim().split('\n').map(JSON.parse)
const h=flow.shift()
const stop=read('saved').last_clip
const ticket={id:req.d.request,pid:h.pid,seq:req.d.seq,clip:stop,sourceBase:h.clip_begin_mono_ns/1e6|0}
assert(ticket.clip.endsWith('101143'))
const sample=(n,t)=>({schema:1,codec:'prores_raw',error:0,seq_ack:ticket.seq,guard:1,
  clip:ticket.clip,uptime_ms:t,state:'recording',submitted:n+3,harvested:n+1,written:n,bytes:50000*n,
  token:'GROUP13_MODE21D30_PRR_AF_V1',encoder_ready:1})
let proof=null,minn=Infinity,maxn=0
const request=Number(req.d.request.split('-')[0])
const validAt=badge.t-3050
for(let t=badge.t-2400;t<=resume.t;t+=200){
  let source=req.t+1,delta=t-source
  let n=flow.filter(f=>f.arrival_mono_ns/1e6<=ticket.sourceBase+delta).length-2
  const next=api.updateProof(ticket,30,proof,sample(n,Math.round(ticket.sourceBase+delta)),t)
  assert(next && (!proof||next.written>proof.written))
  if(t>=badge.t){assert(api.displayable(next,t,validAt));minn=Math.min(minn,n);maxn=Math.max(maxn,n)}
  proof=next
}
assert(maxn>minn)
const now=proof.at, last=sample(proof.written,proof.uptime_ms)
const stale=api.updateProof(ticket,30,proof,last,now+1600)
assert(!api.displayable(stale,now+1600,validAt))
assert(!api.displayable(proof,now,now-6001))
for (const bad of [{guard:0},{state:'idle'},{state:'finalizing'},{error:5},{encoder_ready:0},{clip:'wrong'},
    {seq_ack:17},{written:0},{written:proof.written-1},{bytes:0},{uptime_ms:last.uptime_ms-1},{token:'bad'},{codec:'other'}])
    assert.equal(api.updateProof(ticket,30,proof,Object.assign({},last,bad),now+100),null)
console.log('Replay '+(badge.t-request)+'..'+(resume.t-request)+' ms: direct proof advances '+minn+'..'+maxn+'; stalls/expiry and 13 mismatches rejected.')
