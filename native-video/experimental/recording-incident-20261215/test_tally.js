// Replay the real relative GUI call times. The source-status snapshots
// between UI events are synthesized, not full renderer measurements.
const vm=require("vm"),fs=require("fs"),assert=require("assert");
const dir=process.argv[2];
function replay(ver,drift,negative) {
    const read=f=>fs.readFileSync(dir+'/'+ver+f,'utf8');
    const methods=read('.qml');
    const js={};
    vm.runInNewContext(read('.js'),js)
    const id='1797296128689-5',source=7018,profile='raw_3920_2946_30';
    const clip='/mnt/media_rw/ssd/X2V_RAW/.x2v-staging/X2V_PRR_20261215_085529';
    const events=[],v={schema:1,state:'recording',token:'GROUP13_MODE21D30_PRR_AF_V1',codec:'prores_raw',
        guard:1,encoder_ready:1,seq_ack:2,clip,error:0,bytes:15420000,written:4,submitted:6,harvested:5};
    let at=0;
    const base=761600-drift*1000;
    const ticket=id+' '+source+' 2 '+clip+(ver==='q'?'':' '+base+' 762')+'\n'
    const o={rec:{profileId:profile,session:'up',fresh:true,phase:'idle',backendReady:true,usbHold:false,uptime:761},
       firstWanted:'',firstEpoch:0,firstCount:0,firstStarted:0,firstOwner:0,firstProgressAt:0,firstNativeAt:0,
       publishedSourcePid:source,recorder:{rawRate:true,videoMode:true},modeTransition:{active:false},
       videoGallery:{visible:false},FirstReceipt:js,uiLog:(k,d)=>events.push([at,k,d.frames]),
       Date:{now:()=>1000000+at},FileRequests:{read:(k,url,cb)=>cb(200,k==='prr-ticket'?ticket:JSON.stringify(v))}};
    o.root=o
    vm.runInNewContext(methods.slice(methods.indexOf('    function endFirst()'),methods.indexOf('    Timer {',methods.indexOf('    function readFirst()'))),o);
    o.watchFirst(id);
    o.rec.phase='starting';
    const poll=(ms,count)=>{
        at=ms;o.rec.uptime=Math.floor((761600+ms)/1000);
        v.uptime_ms=base+ms-25;
        v.written=count;v.harvested=count+1;v.submitted=count+3;
        o.readFirst();return o.firstCount>0 && o.canShowFirst(o.firstEpoch);
    }
    poll(950,0);
    const first=poll(2149,4);
    const bridge=poll(2651,14);
    if(negative==='owner')o.publishedSourcePid++;
    if(negative==='error')v.error=7;
    if(negative==='new_seq')v.seq_ack++;
    if(negative==='lost')o.rec.fresh=false;
    if(negative==='stop')v.state='finalizing';
    const after=poll(2815,18);
    const stale=poll(4380,18);
    return [first,bridge,after,stale,events.length];
}
assert.deepEqual(replay('q',0),[true,false,false,false,1]);
for (const drift of [0,304]){
   assert.deepEqual(replay('r',drift),[true,true,true,false,1]);
   for (const bad of ['owner','error','new_seq','lost','stop'])
       assert.deepEqual(replay('r',drift,bad),[true,true,false,false,1])
}
console.log("PASS: first write at 2149ms holds through 2651ms and 2815ms; lost, stale, cancelled, changed replies withdrawn");
