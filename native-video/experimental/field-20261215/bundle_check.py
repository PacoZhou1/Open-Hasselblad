"""Offline release proofs only. This module cannot create a pass marker on device."""
from ui_stage import Path,WORK,P,M,ROOT,HERE
from record_check import audit_take
import json,tarfile,hashlib,subprocess
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text())
def check():
    folder=WORK.parent/'20261215z8/release'
    d=read(folder/'delivery.json')
    assert d==read(WORK/'z8/stage-proof.json')['delivery']
    m=read(folder/'manifest.json')
    assert m['version']==d['version']=='20261215z8'
    assert m['fallback']==m['requires']==M['version']=='20261215z6'
    assert sha((P/M['package']).read_bytes())==M['sha256']==m['parent_sha']
    assert sha((folder/m['package']).read_bytes())==m['sha256']==d['package']
    assert sha((folder/'transfer.tar').read_bytes())==d['sha256']
    def load(path):
        with tarfile.open(path)as t:
            assert len(t.getnames())==len(set(t.getnames()))
            return {f.name:t.extractfile(f).read()for f in t if f.isfile()}
    a=load(folder/'transfer.tar')
    assert len(a)==d['members']
    parts=load(folder/m['package'])
    assert {k[7:]:sha(v)for k,v in parts.items()}==m['files']
    assert all(a[k]==v for k,v in parts.items())
    for name in ['payload.sha','tools.sha']:
        for line in a[name].decode().splitlines():
            sig,key=line.split('  ',1)
            assert sha(a[key])==sig
    run={k:v for k,v in M['runtime'].items()if k not in M['files']}
    for k,v in m['files'].items():
        if k not in {m['boot'],m['stub']}:run[k]=v
    assert run==m['runtime']
    assert all(k not in m['files'] for k in [M['loader'],M['boot'],M['stub'],M['supervisor']])
    for controller in [m['boot'],m['stub']]:
        assert ('exec /system/bin/sh '+M['boot']).encode()in parts['payload'+controller]
    assert a['runtime.sha'] in parts['payload'+m['stub']]
    assert not m['private_map_included'] and not m['extra']['sensor50']
    assert not any(k.endswith('.bin') for k in a)
    assert not any(b'raw_3920_2946_50' in data for k,data in parts.items() if k.endswith(('.sh','.qml','.js')))
    assert read(WORK/'z8/ui-acceptance.json')['sha']==m['sha256']
    rates=[]
    for rate in [24,25,30]:
        c=WORK/'z8'/str(rate)
        result=audit_take(c)
        assert result['status']=='CONTINUOUS'
        assert read(c/'review.json')['afc_human_bookends']
        clip=read(c/'check.json')
        assert clip['noise_filtered']==clip['actual']==result['written'] and clip['restored']
        assert read(c/'decode.json')['apple'].startswith('Apple decode: frame 3')
        rates.append(result)
    proof=dict(version=m['version'],prior=M['version'],transfer=d['sha256'],product=m['sha256'],members=len(a),
               boot_approved=False,installed_permanently=False,validated_before_handoff=rates,
               required=['fresh photo status after USB prompt','Auto6 menu to session and recovery',
                         'physical video first press','new boot and readback'])
    print('PASS',m['version'],d['members'],'files',sum(v['written']for v in rates),'continuous frames; fallback',M['version'])
    (WORK/'z8/field-check.json').write_text(json.dumps(proof,indent=2)+'\n')
if __name__=='__main__':check()
