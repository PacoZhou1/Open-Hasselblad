// Node-only regression harness, concatenated after the actual B5 decoder and candidate.
const a=require('assert').strict, input=JSON.parse(require('fs').readFileSync(0,'utf8'));
const data={m:[],idleRejected:0,sources:[],proxies:[],checks:{}};
const pct=x=>Math.round(x*1e5)/1e3;
const pack=m=>({clipPct:m.clipFraction.map(pct),floorPct:m.floorFraction.map(pct),
    darkPct:pct(m.darkFraction),nearPct:pct(m.nearFraction),median:m.medianBin,
    reason:m.reason,thirds:m.trialThirds,capped:m.shadowCapped});
const admit=(r,t,run,p)=>guardAccept(r,t,run,decode(r,t,{}),p);
const context=r=>({pid:r.pid,fps:r.fps,beganMs:r.epoch_ms-1,running:true});

for (const group of input.real) {
    const run=context(group[0]); let previous=null;
    for (const raw of group) {
        const now=raw.epoch_ms+30;
        const m=admit(raw,now,run,previous);
        a.ok(m.valid,m.reason);a.equal(m.advice12,0);a.equal(m.trialThirds,0);
        const ui=decode(raw,now,{});
        a.deepEqual(m.high,ui.high);a.deepEqual(m.low,ui.low);
        data.m.push({native_id:m.frame,...pack(m),advice12:m.advice12});
        previous=m;
    }
}
a.equal(data.m.length,12);
for (const idle of input.idle) {
    if (idle.hist_sample_fused) continue;
    a.equal(admit(idle,idle.epoch_ms,context(idle)).valid,false);
    data.idleRejected++;
}
a.ok(data.idleRejected>0);

for (const row of input.originals) {
    const m=guardMeasure(...row.stats);
    a.equal(m.trialThirds,0);
    if(row.run==="013949") a.equal(m.capThirds,0);
    data.sources.push({run:row.run,clip:row.clip,index:row.index,native_id:row.native_id,...pack(m)});
}
for (const row of input.proxies) {
    const m=guardMeasure(...row.stats);
    let votes=[0,0,0,0]; votes[m.trialThirds]++;
    for (const v of row.variants) votes[guardMeasure(...v).trialThirds]++;
    data.proxies.push({clip:row.clip,index:row.index,...pack(m),offsetCounts:votes,
        looserStricterThirds:row.thresholds.map(v=>guardMeasure(...v).trialThirds),
        displayOnlyPct:row.displayOnlyPct,rawThreePlusPct:row.rawThreePlusPct});
}
a.equal(data.proxies.length,24);
a.ok(data.proxies.every(v=>v.rawThreePlusPct<0.1 || v.thirds>0));
a.ok(data.proxies.every(v=>Math.max(...v.clipPct)>=0.1 || v.thirds===0));
a.ok(data.proxies.every(v=>v.clip!=="132526" || (v.displayOnlyPct>0 && v.thirds===0)));
a.ok(data.proxies.every(v=>v.clip!=="145619" || v.thirds<=1));

const base=input.real[0][0], run=context(base), start=base.epoch_ms;
const malformed=[{hist_sample_frame_id:0},{hist_sample_frame_id:-2},{hist_sample_fused:false},
    {hist_generation:base.pid+1},{hist_sample_generation:base.pid+1},{pid:base.pid+1},
    {hist_sample_source_us:base.source_ts_us+1},{hist_sample_epoch_ms:start-1},
    {hist_sample_monotonic_ns:1},{shadow_valid:false},{highlight_valid:false},
    {hist_fused_active:false},{white:65535},{clip_source_code:65535},{fps:50},
    {raw_mass:[]},{floor_count:[1,0,0]},{clipped_count:[0,10,0]},
    {sample_count:[11103,22203,11102]},{raw_max:[65535,65535,65535]},
    {raw_mass:base.raw_mass.map((x,i)=>x+(i===7?1:0))},{black:NaN},{black:0}];
for (const patch of malformed) a.equal(admit({...base,...patch},start+10,run).valid,false);
a.equal(admit(base,start+901,run).valid,false);
a.equal(admit(base,start-1,run).valid,false);
a.equal(admit(base,start,{...run,beganMs:start+1}).valid,false);
a.equal(admit(base,start,{...run,running:false}).valid,false);
a.equal(guardAccept(base,start,run,{...decode(base,start,{}),high:[true,true,true]}).valid,false);
data.checks.corruptStaleOrInactiveRejected=malformed.length+5;

function simulated(k,clip=[240,720,240],low=[0,0,0],tail=330) {
    const raw=JSON.parse(JSON.stringify(base));
    raw.sequence+=k; raw.hist_sample_frame_id+=6*k;
    raw.source_ts_us=raw.hist_sample_source_us+=250000*k;
    raw.epoch_ms=raw.hist_sample_epoch_ms+=250*k;
    raw.hist_sample_monotonic_ns+=250000000*k; raw.uptime_ms+=250*k;
    const h=Array(256).fill(0);
    h[0]=low[0]+low[1]+low[2]; h[255]=clip[0]+clip[1]+clip[2]; h[241]=tail;
    h[40]=44408-h[0]-h[255]-h[241];
    raw.floor_count=low;raw.clipped_count=clip;
    raw.raw_max=clip.map(q=>q?64688:61104);raw.raw_mass=h;
    return raw;
}
const vote=(r,p)=>admit(r,r.epoch_ms+15,run,p);
const states=[];
for(let k=0;k<4;++k) {
    const raw=simulated(k),v=vote(raw,states[k-1]);
    states.push(v);
    a.equal(v.advice12,-4*k||0);
    a.equal(vote(raw,v),v);
}
const latest=states[3],none=[0,0,0];
a.equal(vote(simulated(4,none),latest).advice12,0);
a.equal(vote(simulated(4,[0,2,0]),latest).advice12,0);
a.equal(vote(simulated(4,[0,18,0]),latest).advice12,0);
a.equal(vote(simulated(4,[0,132,0]),latest).advice12,-4);
a.equal(vote(simulated(4,undefined,[1200,0,0]),latest).advice12,0);
a.equal(vote(simulated(4,undefined,[750,0,0]),latest).advice12,-4);
a.equal(vote(simulated(3),states[3]),states[3]);
a.equal(vote(simulated(2),latest).valid,false);
a.equal(vote(simulated(10),latest).advice12,0);
const firstRed=vote(simulated(0,[240,0,0]));
a.equal(vote(simulated(1,[0,330,0]),firstRed).advice12,0);
a.equal(vote(simulated(1,[18,330,0]),firstRed).advice12,0);
a.equal(guardCurrent(latest,latest.epochMs+901,run).valid,false);
a.equal(guardCurrent(latest,latest.epochMs,{...run,running:false}).valid,false);
a.equal(guardCurrent(latest,latest.epochMs,run),latest);
data.checks.syntheticRise12=states.map(m=>m.advice12);
data.checks.syntheticReleaseAndIsolation=true;
let shadowVotes=[],priorVote=null;
for(let k=0;k<6;++k) {
    priorVote=vote(simulated(k,undefined,[220,0,0]),priorVote);
    shadowVotes.push(priorVote.advice12);
}
a.deepEqual(shadowVotes,[0,-4,-4,-4,-8,-8]);
a.equal(vote(simulated(6,undefined,[600,0,0]),priorVote).advice12,-4);
data.checks.shadowRise12=shadowVotes;
const onset=[], greenHits=[68,68,75,75,75,58,50];
priorVote=null;
for (let k=0;k<greenHits.length;++k) {
    priorVote=vote(simulated(k,[0,greenHits[k],0]),priorVote);
    onset.push(priorVote.advice12);
}
a.deepEqual(onset,[0,0,0,0,-4,-4,0]);
data.checks.boundary12=onset;
console.log(JSON.stringify(data));
