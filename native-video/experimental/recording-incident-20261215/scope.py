"""Summarize what has actually been verified. A short recording is never a proxy
for a human button press, and being staged never proves a new boot.
"""
from pathlib import Path
import hashlib,json,re,sys
HERE=Path(__file__).resolve().parent
J=HERE.parents[2]/'local-verification/recording-incident-20261215'
sys.path.insert(0,str(HERE.parent/'install-20261215q'))
from verify import check
read=lambda f:json.loads(f.read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def ui_takes(d):
    if not (d/'screen.json').is_file():return []
    data=read(d/'screen.json')
    events=data['events']
    start=[i for i,e in enumerate(events) if e['e']=='shutter' and e['d'].get('source')=='forwarded' and e['d'].get('accepted')]
    if not start or len(start)%2: return []
    result=[]
    for a,b in zip(start[::2],start[1::2]):
        seq=events[a:b];t=seq[0]['t']
        statuses=[(e['t']-t,e['d']['text']) for e in seq if e['e']=='badge']
        ticks=[(dt,60*int(k.group(1))+int(k.group(2))) for dt,v in statuses
              if (k:=re.fullmatch(r'REC\s+(\d+):(\d\d)',v))]
        times=[v for _,v in ticks]
        swaps=[e['t']-t for e in seq if e['e']=='first_red_swap']
        warnings=[dt for dt,v in statuses if '失联' in v or '未接' in v]
        contiguous=bool(times) and times==list(range(times[-1]+1))
        result.append(dict(first_REC_ms=ticks[0][0] if ticks else None,swaps_ms=swaps,
            warnings_ms=warnings,starts_at_zero=bool(times) and times[0]==0,
            seconds_in_order=contiguous,seconds_displayed=times,
            single_red_without_warning=not warnings and len(swaps)==1))
    return result
def verify(tag):
    d=J/tag
    pack=d/'release';D=d/'acceptance'
    m=read(pack/'manifest.json')
    assert m['version']=='20261215'+tag
    assert m['sha256']==sha(pack/m['package'])==read(d/'host.json')['sha256']
    assert (D/'qa-done').read_text().strip()=='PASS' and (D/'rate.rc').read_text().strip()=='0'
    assert (D/'before-user').read_bytes()==(D/'after-user').read_bytes()
    result={'version':m['version'],'package':m['sha256'],'rates':[]}
    for fps in (24,25,30):
        path=D/str(fps);row=check(path,fps)
        assert row==read(path/'check.json')
        assert row['dpc_sites']==5133
        dec=read(path/'frames-tested.json')
        assert dec['distinct'] and dec['decoded_bayer']==2 and dec['apple_rc']==0
        for phase in ['focus','end']:
            s=(path/phase).read_text()
            assert 'E_ObjectDetection_Human(1)' in s and 'E_FocusModes_Afc(4)' in s
        result['rates'].append({k:row[k]for k in ('fps','source_fps','file_seconds','actual','span','continuous','write_peak_ms','noise_filtered','dpc_sites','restored')})
    result['body_telemetry']=ui_takes(d/'body')
    result['body_audit']=read(d/'body/audit.json') if (d/'body/audit.json').exists() else None
    result['cold_telemetry']=ui_takes(d/'cold')
    result['published_receipt']=(D/'publication.json').is_file()
    result['reboot_receipt']=(D/'after-boot.json').is_file()
    return result
def main():
    comparisons={'14h':ui_takes(J/'compare-14h/physical'),'t':ui_takes(J/'t/body')}
    assert comparisons['14h'][0]['first_REC_ms']==5041 and not comparisons['14h'][0]['seconds_in_order']
    assert comparisons['t'][0]['warnings_ms'] and len(comparisons['t'][0]['swaps_ms'])==2
    runs=[verify(t) for t in ['y','z']]
    out=dict(scope='Historical evidence. Receipt presence is not a current live-device check. ALL continuous flags here refer to short software starts.',old_cases=comparisons,builds=runs)
    (HERE/'verification-scope.json').write_text(json.dumps(out,indent=2)+'\n')
    for r in runs:
        print(r['version'],sum(k['actual'] for k in r['rates']),len(r['body_telemetry']),len(r['cold_telemetry']))
if __name__=='__main__':main()
