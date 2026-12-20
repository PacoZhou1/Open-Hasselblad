"""Single acceptance gate. Explain pre-receiver holes and storage losses separately.
Requires a saved take directory. No live connection or mutating the recorder.
"""
from ui_stage import Path,HERE,WORK
import json,sys
sys.path.insert(0,str(HERE.parent/'next-20261215'))
from continuity import audit,extend_ids,require,movie
def source_counts(d):
    info=json.loads((d/'meta.json').read_text())
    h,*records=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    fps=h['fps']
    require(fps in (24,25,30,50) and info['fps']==fps and len(records)>1,'invalid fps')
    require(h['used']==len(records)==h['committed'] and
        h['reserved']==h['used']+h['overflow']==info['seen'] and
        h['coverage_partial']==bool(h['overflow']),'missing or mismatched trace')
    require(all(k['callback_index']==i and k['commit']==1 for i,k in enumerate(records)),'reordered trace')
    ids=[z['native_id'] for z in records]
    stamps=[z['source_us'] for z in records]
    if h['overflow'] and (d/'g50-ids.bin').is_file():extend_ids(d/'g50-ids.bin',h,ids,stamps)
    complete=len(ids)==h['reserved']
    require(all(type(k)==int and k>=0 for k in ids+stamps),'native number format')
    missing=middle=breaks=0
    first=None
    for i in range(1,len(ids)):
        step=ids[i]-ids[i-1]
        require(step>0,'reordered or duplicate frame')
        require(abs((stamps[i]-stamps[i-1])/step-1e6/fps)<600,'source clock conflicts with id')
        if step==1:continue
        a,b=ids[i-1]+1,ids[i]
        if first is None:first=(a-1,b)
        missing+=b-a
        middle+=max(0,min(b,ids[-1]+1-fps)-max(a,ids[0]+fps))
        breaks+=1
    n=info['frames']
    movie((d/'tail').read_bytes(),int((d/'size').read_text()),n,fps,info['bytes'])
    require(0<n<=h['reserved'],'written frames')
    gap=(info.get('raw_gap_before_id',0),info.get('raw_gap_after_id',0))
    if complete:
        require((not any(gap) and first is None) or gap==first,'first discontinuity not corroborated')
        require(info['source_span_raw']==stamps[-1]-stamps[0],'source clock span')
    post=h['reserved']-n
    require(post==info['dropped']+info['lost'],'unexplained loss after callback')
    return dict(rate=fps,span=ids[-1]-ids[0]+1,received=h['reserved'],written=n,coverage=len(ids),
                all_ids=complete,missing_before_receive=missing,events=breaks,interior_missing=middle,
                lost_after_receive=post,first_discontinuity=first)
def audit_take(d):
    counts=source_counts(d)
    if counts['missing_before_receive'] or counts['lost_after_receive']:
        return dict(status='DROP',**counts)
    if not counts['all_ids']:
        return dict(status='PARTIAL',**counts)
    ok=audit(d)
    require(ok['all_ids'] and ok['frames']==counts['written'],'acceptance mismatch')
    return dict(status='CONTINUOUS',**counts)
if __name__=='__main__':
    good=True
    for name in sys.argv[1:]:
        try:
            result=audit_take(Path(name))
        except (OSError,ValueError,KeyError,IndexError,TypeError)as e:
            result={'status':'INVALID','reason':str(e)}
        print(Path(name).name,json.dumps(result))
        good &= result['status']=='CONTINUOUS'
    if len(sys.argv)<2:sys.exit('supply a take directory')
    sys.exit(0 if good else 1)
