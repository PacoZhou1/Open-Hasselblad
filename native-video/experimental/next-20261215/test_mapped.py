"""Bit-equivalence A/B with real projected sites, both RB filters, no coordinate export."""
from whole import *
from g50_map import load_map
def run():
    sites,points=load_map()
    assert len(sites)==5133 and len(points)==42
    for tag,folder in [('clock-map','g50triplet'),('quality5-map','g50colour')]:
        base=D.parent/folder
        side=OUT/tag
        rc=json.loads((side/'receipt.json').read_text())
        assert rc['extra_input'] and rc['mix']==sha(base/'noise.h') and rc['point_mix']==sha(base/'local_mix.h')
        assert rc['binary']==sha(side/'g50.so')
        with tempfile.TemporaryDirectory() as td:
            table,report=experiment(Path(td),base,sites)
            np.savetxt(side/'pass.tsv',table,fmt='%d')
            report.update(scope='Four Mac workers, same real per-body site list on both sides, archival RAW and forced ISO, not a camera timing.',taps=rc['rb'])
            summarize_whole(table,report,side,side/'g50.so')
            for k in ('400_hist_both','6400_hist_both'):
                print(tag,k,report['workload'][k],flush=True)
if __name__=='__main__':run()
