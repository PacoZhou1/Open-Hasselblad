"""Read diagnostics produced by the actual in-camera pre-pass. Never infer activation from a UI toggle."""
import json,sys,re
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'full50-20261214'))
from atoms import parse
sys.path.insert(0,str(HERE.parent/'high-iso-20261213'))
from dark_holdout import tail as mov_exposure
D=HERE.parents[2]/'local-verification/full50-20261214'
def compare(raw,filtered):
    assert raw.shape==filtered.shape and raw.shape[0]>=6
    a,b=[x.astype(float) for x in (raw,filtered)]
    def diff(x):
        # Temporal noise at each site, removing common per-frame offsets.
        vals=[]
        for y in range(2):
            for z in range(2):
                d=np.diff(x[2:,y::2,z::2],axis=0)
                d-=np.median(d,axis=(1,2))[:,None,None]
                vals.append(float(np.median(abs(d))*1.04836))
        return np.array(vals)
    before,after=diff(a),diff(b)
    assert np.all(before>0)
    return dict(before=before.round(3).tolist(),after=after.round(3).tolist(),
                change_percent=(100*(after/before-1)).round(2).tolist(),
                difference_mean=float((b-a).mean()),max_abs=float(abs(b-a).max()),
                changed=float(np.mean(a!=b)),highlight_changes=int(np.sum((a>=11520)&(a!=b))))
def clock(d,meta):
    n=meta['frames']
    fps=meta['fps']
    valid=n==meta['seen'] and not any(meta[k] for k in ['error','dropped','lost','gain_missing_frames'])
    actual=(n-1)*1.e6/meta['source_span_raw']
    count=round(meta['source_span_raw']*fps/1e6)+1
    valid &= count==n and abs(actual-fps)<.05
    result=dict(frames=n,actual=round(actual,4),from_span=count,ok=bool(valid),ids_checked=False)
    if (d/'frames.jsonl').exists():
        h,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
        ids=np.array([f['native_id'] for f in rows],dtype='int64')
        gaps=int(np.sum(np.diff(ids)!=1))
        valid &= h['fps']==fps and not h['coverage_partial'] and len(rows)==n and gaps==0
        result.update(ok=bool(valid),ids_checked=True,gaps=gaps)
    return result
def report(d):
    spec=json.loads((d/'receipt.json').read_text())
    meta=json.loads((d/'meta.json').read_text())
    fps=meta['fps']
    assert fps==spec['fps'] and meta['fourcc']=='aprn'
    token='MODE21_'+('D' if fps==30 else 'C')+str(fps)+'_V1'
    spot=(d/'dpc.txt').read_text()
    sites=int(re.search('OEM mode='+token+r' short open=0 sites=(\d+)',spot)[1])
    assert sites>0 and 'clip mode='+token+' enabled=1 mapped='+str(sites) in spot
    assert re.search('apply mode='+token+r' frame=\d+ rc=0 mapped='+str(sites),spot)
    row=(d/'quality.txt').read_text().strip().splitlines()[-1]
    assert 'X2V_QUALITY v14 hf=still2' in row
    nums={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',row)}
    out={'mode':token,'mapped':sites,'counts':nums,'timing':clock(d,meta)}
    raw=(d/'quality.txt').read_text().split('X2V_QUALITY clock ')[-1].splitlines()[0]
    clk={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',raw)}
    out['source']=clk
    # Manual, constant-exposure runs only. Native ISO is not the camera's
    # still selector: sv=60 can report 400 in still metadata and 800 on video.
    lo,hi=map(int,re.search(r'video_iso=(\d+):(\d+)',row).groups())
    exposure=mov_exposure(d/'tail')
    native=int(exposure['nativeVideoISO'])
    assert 0<native<=409600 and native==lo==hi,(exposure,lo,hi)
    if spec['sv']==108:
        # SV is the dial. The video path may apply another effective gain:
        # e.g. X2V_PRR: selector 6400, native 12672. The exact native match
        # across every sampled frame and the MOV is enforced above.
        assert int(exposure['isosensitivity'])==6400 and native>=800
    expected_nr=native>=800
    out['exposure']=exposure
    out['mov']=parse(d)
    checks=[out['timing']['ok'],nums['seen']==meta['frames'],not nums['missing'],
        clk['samples']==meta['frames'],clk['span']==meta['source_span_raw'],
        clk['breaks']==clk['reversals']==0,clk['longest']*fps<1.4e6,
        ((clk['last']-clk['first'])&0xffffffff)+1==clk['samples'],
        nums['active']==(nums['seen'] if expected_nr else 0),
        nums['bypass']==(0 if expected_nr else nums['seen'])]
    if spec['probe']:
        dtype=np.dtype([('id','<u4'),('iso','<u4'),('black','<u4'),('gate','<u4'),('cap','<u4'),
                       ('before','<u2',(128,128)),('after','<u2',(128,128))])
        x=np.fromfile(d/'quality.bin',dtype)
        assert x.size==10 and np.all(np.diff(x['id'])==1)
        m=compare(x['before'],x['after'])
        out.update(test_frame_iso=x['iso'].tolist(),gates=x['gate'].tolist(),same_tile=m)
        if expected_nr:
            checks += [m['changed']>.01, np.mean(m['change_percent'])<0,
                       not m['highlight_changes'],abs(m['difference_mean'])<1.5]
        else:checks += [m['changed']==0]
    out['ok']=bool(all(checks))
    (d/'quality-acceptance.json').write_text(json.dumps(out,indent=2))
    return out
if __name__=='__main__':
    for name in sys.argv[1:]:
        result=report(D/name)
        print(name,result)
        if not result['ok']:sys.exit(1)
