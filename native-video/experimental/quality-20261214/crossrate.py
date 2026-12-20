"""Classify persistent dark outliers on decoded PRAW; do not publish coordinates."""
import sys,json
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/p) for p in ('full50-20261214','high-iso-20261213')]
import dark_holdout as dh
from movie_prefix import compact
D=HERE.parents[2]/'local-verification/full50-20261214'
def overlap(tags):
    maps=[set(a) for a in json.loads((dh.PRIV/'col-projected.json').read_text())]
    hist=set(json.loads((dh.PRIV/'strong.json').read_text()))
    assert len(maps)==3 and len(tags)>1
    out={}
    def count(s):
        return {'n':len(s),'r':sum(int(k%2==0) for k in s),'b':sum(int(k%2==1) for k in s),
                'matching_tables':[len(m&s) for m in maps],'old_dark':len(hist&s)}
    sites=[]
    for tag in tags:
        with compact(D/tag,12) as (f,n):
            assert n==12
            c=Counter(x for a in dh.frames(f,n) for x in dh.spikes(a))
        stable={k for k,v in c.items() if v>=8}
        out[tag]=dict(**count(stable),all_ten=sum(v==10 for v in c.values()),
                      iso=dh.tail(D/tag/'tail'))
        sites.append(stable)
    out['all']=count(set.intersection(*sites))
    out['any']=count(set.union(*sites))
    out['criteria']={'skip':2,'decode_next':10,'min_votes':8,'same_color_gap_gt':dh.GAP}
    print(json.dumps(out,ensure_ascii=False))
    return out
if __name__=='__main__':
    dest=D/'crossrate.json'
    data=overlap(sys.argv[1:] or ['fast2r24','fast2r25','fast1r30'])
    dest.write_text(json.dumps(data,indent=2)+'\n')
