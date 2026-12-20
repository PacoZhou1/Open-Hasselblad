"""Block the simulated writer for every possible frame-aligned start.
Includes the unretired write plus pending complete samples. Not actual drops."""
from pathlib import Path
import itertools,json,struct,sys
HERE=Path(__file__).resolve().parent
W=HERE.parents[2]/'local-verification/remaining-20261214/trial-j'
sys.path.insert(0,str(HERE.parent/'full50-20261214'))
from atoms import parse
def model(tag,stall):
    d=W/tag
    movie=parse(d)
    m=json.loads((d/'meta.json').read_text())
    buf=(d/'tail').read_bytes()
    loc=buf.index(b'stsz',buf.rindex(b'moov'))+16
    sizes=struct.unpack_from('>'+str(movie['frames'])+'I',buf,loc)
    total=[0,*itertools.accumulate(sizes)]
    n=stall*int(movie['fps'])//1000+1
    # Upper envelope: no bytes retired until the whole stalled write
    # returns, including a previous partial page. No starting backlog.
    windows=[total[i+n]-total[i]+4095 for i in range(len(sizes)-n+1)]
    assert sum(sizes)==m['bytes']
    return dict(samples=len(sizes),movie_fps=m['fps'],write_ms_observed=m['write_ms_max'],
        peak_MiB_observed=round(m['queue_max']/2**20,2),
        n=n,peak_MiB_model=round(max(windows)/2**20,2),
        oversize_windows={str(cap):sum(v>cap*2**20 for v in windows) for cap in [32,48,64,80,96]},
        total_windows=len(windows))

def run():
    clips=['sq24','sq24r','sq25','sq30','g3afplain','g3mf2','g3stretch']
    out={str(ms):{tag:model(tag,ms) for tag in clips} for ms in [286,337,400]}
    (HERE/'ring-budget.json').write_text(json.dumps(out,indent=2)+'\n')
    print([(n,v['peak_MiB_model']) for n,v in out['337'].items()])
if __name__=='__main__':run()
