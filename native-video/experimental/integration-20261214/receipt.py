"""Combine dated evidence only. Does not query devices, start workers or modify a release."""
from pathlib import Path
import json,hashlib,tarfile,statistics
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
B=ROOT/'local-verification/remaining-20261214'
OUT=B/'20261214j'
def read(f):return json.loads(f.read_text())
def sha(x):return hashlib.sha256(x).hexdigest()

def report():
    issued=read(OUT/'manifest.json')
    file=OUT/issued['package']
    assert not issued['installed'] and not issued['boot_entry'] and not issued['body_map']['included']
    assert sha(file.read_bytes())==issued['sha256']
    parent=read(ROOT/'releases/x2v-20261214h-controls/manifest.json')
    assert issued['parent']==parent['version']==read(B/'handback.json')['boot']
    assert parent['sha256']==issued['parent_sha']
    assert not set(issued['files']).intersection(parent['runtime'])
    # Older per-variant receipts hardcoded the name "cross". Do not use
    # that label to infer a kernel. Bind binary + checked headers + source.
    for fps in issued['fps']:
        d=B/'integrated'/str(fps)
        r=read(d/'receipt.json')
        assert r['tag']=='integrated' and r['fps']==fps and r['elf_abi_match']
        assert sha((d/'resident.c').read_bytes())==r['source']
        assert all(sha((d/k).read_bytes())==v for k,v in r['headers'].items())
        assert 'Five samples' in (d/'noise.h').read_text()
        assert 'x2v_choose_nr_band(iso,ae[1])' in (d/'fused_nr.h').read_text()
        assert 'x2v_local_load' in (d/'resident.c').read_text()
        assert r['sha256']==issued['files'][f'/system/lib64/libx2v_quality{fps}_20261214j.so']
    with tarfile.open(file) as tf:
        names=tf.getnames()
        assert len(names)==len(set(names))==len(issued['files'])
        for member in tf:
            assert member.name.startswith('payload/') and member.isfile()
            key=member.name[7:]
            payload=tf.extractfile(member).read()
            assert sha(payload)==issued['files'][key]
            assert not key.startswith('/system/etc/') and 'supplement.bin' not in key
            if key.endswith(('.qml','.js','.sh')):
                ref=OUT/('ui' if not key.endswith('.sh') else '')/Path(key).name
                assert ref.read_bytes()==payload
    cases=read(B/'evidence.json')['cases']
    fir=read(B/'all-fir-noise.json')
    extra=read(B/'extra-map-check.json')
    results={}
    for name,x in fir.items():
        c=cases[name];spot=extra['checks'][name]
        assert c['continuous'] and c['recorded']==x['frames']==c['expected']
        assert spot['2048']['after']==0 and spot['2048']['new']==0
        results[name]=dict(fps=x['fps'],iso=int(x['exposure']['isosensitivity']),
            video_iso=int(x['exposure']['nativeVideoISO']),written=c['recorded'],expected=c['expected'],
            reference=x['reference_filter'],sigma_change_pct=x['temporal_paired_sigma_delta_pct'],
            decoded_supplement_check={'strict':spot['2048'],'lower_threshold':spot['1024']})
    assert len(results)==6
    assert sum(x['written'] for x in results.values())==2364
    m=cases['roomnew']
    assert m['continuous'] and m['recorded']==497
    assert 'active=497 bypass=0 missing=0 video_iso=400:400' in str(m['filter'])
    assert 'base=5091 additions=42 effective=5133' in (B/'roomnew-dpc.txt').read_text()
    comparison=read(B/'comparison/temporal.json')['cases']
    a,b=[comparison[k] for k in ('roomfir','roomnew')]
    assert a['exposure']==b['exposure'] and a['prr_gain']==b['prr_gain']
    dr=read(B/'play/pool-guard/receipt.json')
    assert dr['parent_sha256']==read(B/'play/pool/receipt.json')['sha256']
    assert not dr['installed'] and dr['host_build_only']
    weave=read(B/'weave/recover.json')
    sine=read(B/'weave/holdouts.json')['sine']
    assert all(p[k][1]<=p[k][0]+.1 for p in sine for k in ['luma','chroma'])
    c24=read(B/'weave/blue.json');c25=read(B/'weave/star.json')
    assert c24['frames']==249 and c24['temporal_pairs']==248 and c25['frames']==103
    return dict(date='2026-12-14',unit='X2D II 100C',snapshot_at_handback='20261214h',
        offline_candidate=dict(version=issued['version'],sha256=issued['sha256'],entries=len(names),
            boot=False,installed=False,tested_as_unit_on_camera=False,private_map_included=False,
            noise_kernel='v14-still2-fir5-band-body',checked_rates=issued['fps'],
            auto_phocus_default=issued['usb_auto_default'],player=list(issued['inherited'])[0].split('/')[-1]),
        distinct_component_trials=dict(front_end_14i=read(B/'evidence.json')['physical'],
            raw_dark_recordings_before_optional_supplement=results,extra_count=extra['extra'],
            roomnew_30p=dict(written=m['recorded'],video_iso=400,metadata_iso=6400,filter_band=1600,
                temporal_sigma_off_vs_on={k:[r['areas'][k]['sigma'] for r in [a,b]] for k in a['areas']}),
            negative_controls={k:[cases[k]['recorded'],cases[k]['expected']] for k in ['hday','roomref','roompair']}),
        host_only=dict(weave_frames_per_clip=10,weave_sines=len(sine),
            teeth24=c24,star25=c25,
            weave_hf={k:[r['display'][m+'-mhc']['hf_colour_luma'][0] for m in ['original','bounded']] for k,r in weave['real'].items()},
            play_guard=dr['sha256'],timing_history=read(B/'latency/history.json')['median'],
            g50_no_device_rate_inferred=read(B/'g50triplet/comparison.json')['time'],
            dctl_in_resolve=read(B/'comparison/post/verification.json')['resolve_tested']))
if __name__=='__main__':
    result=report()
    (HERE/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['offline_candidate'])
