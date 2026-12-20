"""Summarize retained timings; do not assume adjacent process IDs imply time."""
from continuity import *
from statistics import median
from collections import defaultdict
def run():
    workspace=ROOT/'local-verification'
    base=workspace/'boot-20261215'
    results={}
    times=defaultdict(list)
    for d in sorted(base.glob('20261215z*/acceptance')):
        first,last=[json.loads((d/f'{k}-device.json').read_text())for k in ['before','after']]
        trace=(d/'helpers.log').read_text()
        pids=re.findall(r'pid: (\d+), .*?name: camera-test\b',trace)
        count=trace.count('DBusProxy::onGetAllFinished')
        assert pids[0]==first['factory'] and last['factory'] not in pids and count==len(pids)
        incoming=[]
        for rate in (24,25,30):
            log=(d/str(rate)/'session').read_text()
            owner=re.search(r'owned_service pid=(\d+)',log)[1]
            assert owner not in pids
            edges=['s9_preflight','stock_stopped','owned_ready','s9_still_finished','video_keys_guard_armed','s9_colour','enter_ok']
            stamps=[float(re.search(r'^([0-9.]+) '+edge,log,flags=re.M)[1]) for edge in edges]
            assert min(np.diff(stamps))>0
            for k,a,b in zip(edges[1:],stamps,stamps[1:]):times[k].append(b-a)
            incoming.append(round(stamps[-1]-stamps[0],2))
        results[d.parent.name]=dict(exits=count,all_owned_receivers_distinct_from_helpers=True,entry_24_25_30=incoming)
    ref=json.loads((base/'20261215z6/video1-proof.json').read_text())
    out=dict(scope='Retained rate sessions, not a new device run; no timestamped linkage between helper exits and a given handoff.',
        batches=results,stages_median_s={k:round(median(v),3)for k,v in times.items()},
        z6_video_boot=ref['timings'])
    print(out['stages_median_s'])
    (workspace/'next-20261215/boot-history.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
