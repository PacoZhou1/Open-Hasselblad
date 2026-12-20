from test_switch import read,STAGE
from levels import decoder
import subprocess,json
real=json.loads((STAGE/'device/20261216a3/50-6400/hist.json').read_text())
script=decoder(read('ExposureAssistData.js')).removeprefix('.pragma library')
script+='\nlet r='+json.dumps(real)+';\n'+"""
const assert=require('assert');
const t=r.epoch_ms, n=r.sample_count, total=n.reduce((a,b)=>a+b);
assert.equal(total,44408);
const d=decode(r,t,{});
assert(d.valid && d.lowValid && d.highValid);
console.log('real',r.floor_count,r.clipped_count,d.low,d.high);
let x=Object.assign({},r,{floor_count:[0,0,0],clipped_count:[0,0,0]});
for(let ch=0;ch<3;ch++) {
    const c=n[ch];
    let a=[0,0,0],b=[0,0,0];
    a[ch]=Math.ceil(c/1000);b[(ch+1)%3]=Math.ceil(n[(ch+1)%3]/100);
    const h=new Array(256).fill(0);
    h[0]=b[(ch+1)%3];h[255]=a[ch];h[100]=total-h[0]-h[255];
    let v=decode({...x,raw_mass:h,floor_count:b,clipped_count:a},t);
    assert(v.histogram[255]>0 && v.histogram[0]>0);
    assert(v.high[ch] && v.low[(ch+1)%3]);
    assert(!v.low[ch] && !v.high[(ch+1)%3]);
}
"""
script+="""
let y=new Array(256).fill(0);y[18]=total-1;y[255]=1;
let hi=decode({...x,raw_mass:y},t);
assert(hi.valid && hi.histogram[255]>0 && !hi.high.some(Boolean));
y[255]=0;y[18]=total;
let mid=decode({...x,raw_mass:y},t);
assert(mid.valid && mid.histogram[255]===0 && mid.histogram[0]===0);
assert(!decode({...x,raw_mass:[]},t).valid);
assert(!decode({...x,raw_mass:y,clipped_count:[1,0,0]},t).valid);
assert(!decode(r,t+1550).valid);
assert(!decode({...x,shadow_valid:false,raw_mass:undefined},t).lowValid);
console.log('PASS: channel coverage, small white tail, honest empty edges, stale and corrupt snapshots');
"""
subprocess.run(['node'],input=script,text=True,check=True)
