"""Two passive /proc snapshots, no tracing or scheduler changes."""
import re,sys,json
from pathlib import Path
from collections import Counter
def read(folder):
    def data(w,ext):return (folder/(w+'.'+ext)).read_text().splitlines()
    def sample(w,ext):
        out={}
        for line in data(w,ext):
            m=re.match(r'(\d+) \((.*)\) (.*)',line)
            if not m:continue
            f=m[3].split()
            if len(f)<39:continue
            out[m[1],f[19]]=(m[2],int(f[11])+int(f[12]),int(f[16]),int(f[36]),int(f[38]))
        return out
    def cpus(w):return list(map(int,data(w,'cpus')[0].split()[1:9]))
    ticks=sum(cpus('end'))-sum(cpus('begin'))
    assert ticks>0
    result={'idle_pct':round(100*(cpus('end')[3]-cpus('begin')[3])/ticks,2)}
    for ext in ['tasks','ps']:
        initial=sample('begin',ext)
        final=sample('end',ext)
        buckets=Counter()
        for tid,(name,t,nice,cpu,policy) in final.items():
            if tid not in initial: continue
            diff=t-initial[tid][1]
            if diff<=0:continue
            buckets[name+' '+str(nice)+'/'+str(policy)]+=diff
        result[ext]={k:round(400*v/ticks,2) for k,v in buckets.most_common(32)}
    (folder/'cpu.json').write_text(json.dumps(result,indent=2))
    return result
if __name__=='__main__':
    m=read(Path(__file__).resolve().parents[3]/'local-verification/full50-20261214'/sys.argv[1])
    print('idle',m['idle_pct'])
    for ext in ['ps','tasks']:print(ext,dict(list(m[ext].items())[:18]))
