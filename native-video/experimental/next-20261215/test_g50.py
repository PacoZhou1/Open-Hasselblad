"""Replay the Z6 handoff contract against G50 captures; no rate alias in normal session."""
from pathlib import Path
import json,sys,subprocess,tarfile,tempfile,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
T=HERE.parent/'transition-20261214'
sys.path.insert(0,str(T))
import test_handoff as proto
OUT=ROOT/'local-verification/next-20261215/g50'
P=ROOT/'releases/x2v-20261215z6-boot'
TOKEN='GROUP13_MODE21G50_X2V_QA'
D30='GROUP13_MODE21D30_PRR_AF_V1'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def selection(source,record):
    tag=record['name']
    d=OUT/'candidates'/tag
    assert record['binary']==sha(d/'g50.so') and record['config']==sha(d/'view.conf')
    assert record['driver']==20 and record['geometry']==[3888,2912,50] and record['monitor']==25
    assert TOKEN.encode() in (d/'g50.so').read_bytes()
    assert source.count('\n 30)')==2 and source.count(D30)==2
    s=source.replace('\n 30)','\n 50)').replace('        30) ep_tag=', '        50) ep_tag=').replace(D30,TOKEN)
    assert '50) ep_tag='+TOKEN in s and 'RESIDENT='+TOKEN in s
    return proto.extract(s)
def run():
    meta=json.loads((P/'manifest.json').read_text())
    assert sha(P/meta['package'])==meta['sha256']
    with tarfile.open(P/meta['package']) as f:
        original=f.extractfile('payload'+meta['session']).read().decode()
    snapshots=proto.T/'trial-j'
    manifest=json.loads((OUT/'comparisons.json').read_text())
    scripts=[selection(original,x) for x in manifest]
    assert len(scripts)==7 and len(set(scripts))==1
    original_program=proto.extract(original)
    good=['ok','native13','cold']
    bad=['inactive','unready','ignored','no_status','prompt','no_colour','unarmed',
        'lost','shutting','replaced','malformed','broken','blank','stale','keys',
        'other_rate','old_recording','late_raw','inactive_guard','no_isp']
    receipts={}
    with tempfile.TemporaryDirectory() as folder:
        proto.T=Path(folder)
        directory=proto.T/'trial-j'/'sq50'
        directory.mkdir(parents=True)
        other=directory.parent/'sq30'
        other.mkdir()
        for tag in ['g3mf2','g3afplain','g3day']:
            view=json.loads((snapshots/tag/'pre').read_text())
            assert view['token']==D30
            def write(path,token):
                value=dict(view,token=token)
                (path/'pre').write_text(json.dumps(value))
            write(directory,TOKEN)
            if view['seq_ack']!=1:
                assert not proto.replay(scripts[0],'ok',50)['published']
                receipts[tag]=dict(accepted=[],rejected=['previous take seq_ack='+str(view['seq_ack'])])
                continue
            outcomes={k:proto.replay(scripts[0],k,50)['published'] for k in good+bad}
            for k,ok in outcomes.items():assert ok==(k in good),(tag,k,ok)
            write(directory,D30)
            assert not proto.replay(scripts[0],'ok',50)['published']
            write(other,TOKEN)
            assert not proto.replay(original_program,'ok',30)['published']
            receipts[tag]=dict(accepted=good,rejected=bad+['D30 as G50','G50 as D30'])
    record=dict(scope='host: Z6 entry tail with only test rate & token substituted, not a camera launcher',
                settings='G50 3888x2912, 25p monitor. Adapter compatibility names alone are not evidence.',tests=receipts)
    (OUT/'handoffs.json').write_text(json.dumps(record,indent=2)+'\n')
    print('PASS',sum(len(t['accepted'])+len(t['rejected']) for t in receipts.values()),'host handoffs')
if __name__=='__main__':run()
