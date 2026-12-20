"""Receipt from the device test files; operates on stored metadata only."""
from pathlib import Path
import json,statistics,sys
from prepare_test import B,W,ROOT,sha,J,M
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'throughput-20261214'))
from evidence import interval
from verify_controls import route
from atoms import parse
def load(f):return json.loads(f.read_text())
def rate(d):
    check=load(d/'verdict.json')
    m=load(d/'meta.json')
    meta=parse(d)
    assert meta['fps']==m['fps'] and m['width']==3888 and m['height']==2912
    row=dict(fps=m['fps'],recorded=m['frames'],time_s=round(meta['duration'],5),
             peak_write_ms=m['write_ms_max'],file_check='MOV final sample tables')
    if m['fps']==50:
        assert check['coverage'] and check['pipeline']['written']==m['frames']==check['metrics']['frames']
        ns=check['estimated_source_periods']
        row.update(source=ns,missed=ns-m['frames'],gaps=check['skipped_id'],
                   drops=m['dropped'],timing_pass=check['timing_pass'],
                   actual_fps=check['actual_throughput'],monitor_fps_target=25,
                   pre_ms=check['stages_ms_avg_p50_p95_p99_max']['prepare'][0])
    else:
        assert interval(d)==check
        if (d/'check').exists():row['af_report']=route(d/'check')
        row.update(source=check['expected'],missed=check['missing'],timing_pass=check['continuous'],
                   actual_fps=check.get('rate_measured'),id_bounds=[check['first_id'],check['last_id']])
    if (d/'verified.json').is_file():
        dec=load(d/'verified.json')
        assert dec['fps']==m['fps'] and dec['frames_decoded']==dec['frames']==m['frames']
        row.update(decoded=dec['frames_decoded'],distinct_frame_crc=dec['different_crc'])
    if (d/'noise.json').is_file():
        noise=load(d/'noise.json')
        x=noise['exposure']
        assert x['isosensitivity']=='6400' and x['nativeVideoISO']=='12672'
        assert abs(float(x['shutterspeed_time'])-.01)<.000001
        count=5091 if d.name=='j30oem' else 5133
        assert 'enabled=1 mapped='+str(count) in (d/'spot.txt').read_text()
        assert ' active='+str(m['frames'])+' bypass=0 missing=0' in (d/'stats').read_text()
        row.update(mapped=count,damaged_gt_2048=noise['persistent'],damaged_gt_1024=noise['hot_detail']['1024'][0],
                   noise_u16=[round(x,2) for x in noise['temporal_paired_sigma']])
    return row

def summarize():
    assert sha((J/M['package']).read_bytes())==M['sha256']
    shots={d.name:rate(d) for d in sorted(W.iterdir()) if d.is_dir() and (d/'verdict.json').exists()}
    counts={'j24map':236,'j25map':271,'j30map':382,'j30scene':801,'j30first':277,'j30warm':246,
            'j30owner':178,'j30oem':320}
    for k,n in counts.items():assert shots[k]['timing_pass'] and shots[k]['recorded']==n
    report=dict(model=M['model'],firmware=M['firmware'],date='2026-12-14',candidate=M['version'],
        package_sha256=M['sha256'],boot_at_start='20261214h',trial_only=True,
        selected_evidence=shots,
        owner_30p_confirmed=['detection reminder','00:00','physical record/stop in video mode'],
        notes=['J = integrated 14j trial. G50 and Quick are independent comparisons.',
               '24/25 record source bounds and discontinuities; 30 and 50 record per-frame events.',
               'Strong dark points: red/blue same-colour neighbour gap over 2048 in 8/10 PRAW frames after skipping two.',
               'No guarantee for untested longer or hotter shoots.'])
    (HERE/'hardware.json').write_text(json.dumps(report,indent=2)+'\n')
    print('14j',sum(counts.values()),'samples across',len(counts),'tested clips')
if __name__=='__main__':summarize()
