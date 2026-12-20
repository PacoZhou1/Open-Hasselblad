"""Summarize the same 404-frame clip. No pixels, camera names, paths or boot operations."""
import json
from statistics import median
from pathlib import Path
HERE=Path(__file__).resolve().parent
P=HERE.parents[2]/'local-verification/remaining-20261214/play'
def run():
    scenes=['photo-on','photo-on','photo-on','photo-on','photo-off','photo-off','video-on','video-on']
    observed=[205,203,222,281,343,352,192,291]
    rows=[]
    logs=sorted(P.glob('*meter-*.json'),key=lambda p:p.stem.rsplit('-',1)[-1])
    assert len(logs)==len(scenes)
    for p,scene,expected in zip(logs,scenes,observed):
        d=json.loads(p.read_text())
        r=d['report'];v=r['meter'];end=d['states'][-1]
        assert v['sourceOk'] and end['count']==404 and end['fps']==30 and end['phase']=='ended'
        assert bool(r.get('video'))==(scene=='video-on')
        assert v['swaps']==expected and v['swaps']<=v['loaded']<=v['requested']<=r['published']
        rows.append(dict(scene=scene,player=r['player'],local_notice=bool(r['fast']),
            width=end['width'],height=end['height'],duration_ms=r['elapsed'],published=r['published'],
            requested=v['requested'],loaded=v['loaded'],distinct_swap_callbacks=v['swaps'],
            first_ms=v['firstMs'],max_gap_ms=v['maxGapMs'],errors=v['errors'],
            frame_ms=[round(median(x),2)for x in zip(*(o['frame_ms'] for o in d['states']))]))
    out=dict(input_frames=404,fps=30,scope='isolated player, original PRAW, regular QML render, not panel scanout',runs=rows)
    (HERE/'screen-results.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
