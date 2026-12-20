"""Build the shareable offline review. Do not export calibration, paths or PIDs."""
from pathlib import Path
from hashlib import sha256
import json, tarfile
from entry_trace import traced
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/next-20261215'
P=ROOT/'releases/x2v-20261215z6-boot'
VERSION='20261215z7'
def load(p):return json.loads(p.read_text())
def data(name):return load(OUT/(name+'.json'))
def digest(path):return sha256(path.read_bytes()).hexdigest()
def read_payload(root):
    m=load(root/'manifest.json')
    pkg=root/m['package']
    assert digest(pkg)==m['sha256']
    content={}
    with tarfile.open(pkg) as a:
        for member in a:
            assert member.isfile() and member.name.startswith('payload/')
            key=member.name[7:]
            assert key not in content
            b=a.extractfile(member).read()
            assert sha256(b).hexdigest()==m['files'][key]
            content[key]=b
    assert content.keys()==m['files'].keys()
    return m,content
def boot():
    base,prev=read_payload(P)
    root=OUT/VERSION/'release'
    r,trial=read_payload(root)
    assert r['version']==VERSION and r['requires']==r['fallback']==base['version']
    assert r['parent_sha']==base['sha256'] and not r['private_map_included']
    assert r['rates']==base['rates'] and r['firmware']==base['firmware'] and r['player']==base['player']
    old=base['version']
    normalize=lambda b:b.replace(old.encode(),VERSION.encode()).replace(old.encode('utf-16le'),VERSION.encode('utf-16le'))
    normal={k.replace(old,VERSION):normalize(v)for k,v in prev.items()}
    assert normal.keys()==trial.keys()
    changed=sorted(Path(k).name for k in trial if trial[k]!=normal[k])
    assert changed==sorted(['main.qml',*[Path(r[x]).name for x in ('session','boot','stub','supervisor')]])
    def once(s,k,v):
        assert s.count(k)==1
        return s.replace(k,v)
    assert traced(normal[r['session']].decode(),once).encode()==trial[r['session']]
    assert all(r['runtime'].get(k)==v for k,v in base['runtime'].items() if k not in prev)
    assert base['boot'].encode() in trial[r['boot']] and base['boot'].encode() in trial[r['stub']]
    assert not any(b'GROUP13_MODE21G50_X2V_QA' in b for b in trial.values())
    a=data(VERSION+'/host')
    assert a['sha256']==r['sha256']
    bt=data(VERSION+'/bt-host')
    assert bt['parent']==r['sha256']
    return dict(version=VERSION,parent=old,sha256=r['sha256'],files_checked=len(trial),delta=changed,
        verified_session_delta='entry timing only',installed=False,handoff_scenarios=sum(map(len,a['handoff'].values())),
        power_thermal_scenarios=a['power_and_thermal'],isolated_bt=bt,
        retained_previous_device_data=data('boot-history'))

def recording():
    qa=data('g50/routes')
    assert qa['source']==data(VERSION+'/release/manifest')['sha256']
    study={}
    for tag in qa['cases']:
        t='g50/'+tag
        rc=data(t+'/receipt')
        sha=digest(OUT/t/'g50.so')
        assert sha==rc['binary']==qa['cases'][tag]['sha256']
        assert rc['config']==digest(OUT/t/'view.conf')
        assert rc['tail']==digest(HERE/'long_ids.h')
        assert rc['callback']==digest(OUT/t/'frame_evidence.h')
        assert not rc['camera_tested'] and rc['driver']==20 and rc['geometry']==[3888,2912,50]
        if 'dpc' in rc:
            assert rc['dpc']==digest(OUT/t/'input_dpc.h') and rc['extra_rule']==digest(HERE/'shadow.h')
        if tag in ('clock-map','quality5-map'):
            ck=data(t+'/pass')
            assert ck['receiver']==sha and ck['input']==digest(OUT/t/'pass.tsv')
            assert ck['fixed_test_defects']==5133
            study[tag]=ck
    clock=data('g50/clock/test')
    assert clock['receiver']==qa['cases']['clock']['sha256']
    assert clock['simulated'] and clock['id_count']==90000
    return dict(accepted_on_camera=False,rate=50,frame_size=[3888,2912],monitor_hz=25,
                timing_scope='Mac without camera DMA, AF, encoder, SSD or heat. ISO injected.',
                routes=qa,checks=study,clock=clock,stored_map_test=data('g50/map'),
                past_clips=data('continuity'))
def sites():
    tests=data('daily/tests')
    checks=data('daily/progressive-tests')
    assert len(checks)==5 and len(tests)==10
    trials=data('daily/build')+data('daily/progressive')
    assert len({p['product']for p in trials})==9
    for doc in trials:
        fps=doc['rate']
        folder=('progressive' if doc.get('progressive')else
                'plus-shadow' if doc['lower_shadow_only'] else 'source')
        d=OUT/'daily'/folder/str(fps)
        assert digest(d/f'quality{fps}.so')==doc['product'] and not doc['installed']
        assert digest(d/'resident.c')==doc['source']
    shadow=data('g50/quality5-shadow-map/shadow')
    assert shadow['progressive']==digest(OUT/'g50/quality5-progressive-map/g50.so')
    return dict(scope='Postcodec residual estimates and injected spikes. No live measurements.',
        prior_study=data('g50/ancestry'),g50_test=shadow,stability=data('daily/stability'),
        tests=tests,progressive=checks,builds=trials,residuals=data('daily/residuals'))
def six():
    bundle=OUT/'auto6/X2V-Auto6-Mac-arm64.zip'
    a=data('auto6/build')
    u=data('auto6/native-report')
    c=data('auto6/scene')
    assert digest(bundle.parent/'auto6-host')==a['versions']['host']['sha256']==c['binary']==u['binary']
    assert digest(bundle.parent/'auto6-aarch64')==a['versions']['aarch64']['sha256']
    assert u['pixels_identical']==data('auto6/decoded')['decoded']
    return dict(accepted_on_camera=False,scene=c,build=a,zip_sha256=digest(bundle),
            verified=data('auto6/decoded'),native=u,group=data('auto6/groups'))

def main():
    playback=data('play/report')
    for k in ('overlap','overlap-guard'):
        assert playback[k]['hash']==data(f'play/{k}/receipt')['sha256']
    g=data('green')
    reviewed=dict(scope='Host-only follow-up to installed Z6. Camera results below are retained historical data only.',
        boot=boot(),recording=recording(),auto6=six(),playback=playback,sites=sites(),
        false_colour=dict(pairs=g['measured'],synthetic=g['summary'],chair_proxy=data('chair'),still_simulation=data('green-holdout')))
    raw=json.dumps(reviewed,indent=2,ensure_ascii=False)+'\n'
    assert all(key not in raw for key in ('/Users/','/blackbox/','/mnt/','/factory_data/','serialNumber'))
    (HERE/'evidence.json').write_text(raw)
    print('PASS',len(raw),'bytes,',reviewed['boot']['delta'])
if __name__=='__main__':main()
