"""Release-byte tests; no live camera needed."""
from delta import *
from test_handoff import extract,replay
import json,tempfile,subprocess,tarfile,os
def test(pkg):
    m=json.loads((pkg/'manifest.json').read_text())
    tar=pkg/m['package']
    assert logic.sha(tar.read_bytes())==m['sha256']
    with tarfile.open(tar) as ar:
        p={n.name[7:]:ar.extractfile(n).read() for n in ar}
    assert {k:logic.sha(v) for k,v in p.items()}==m['files']
    for k,v in p.items():
        if k.endswith('.sh'):subprocess.run(['sh','-n'],input=v,check=True)
    assert p[m['watch']].decode()==logic.parts()['af-watch.sh']
    program=extract(p[m['session']].decode())
    good=['ok','native13','cold']
    bad=['inactive','unready','ignored','no_status','prompt','no_colour','unarmed',
         'lost','shutting','replaced','malformed','broken','blank','stale','keys',
         'other_rate','old_recording','late_raw','inactive_guard','no_isp']
    evidence={}
    for rate in [24,25,30]:
        evidence[str(rate)]={k:replay(program,k,rate) for k in good+bad}
        for k,v in evidence[str(rate)].items():assert (k in good)==v['published']
    sup=p[m['supervisor']].decode()
    sample=sup.split("        state=$1 temp=$2\n",1)[1].split("\n    ' x2v ",1)[0]
    cases=[('1 1 0','Low','Active','0'),('2 3 0','Moderate','Suspend','0'),
           ('3 4 1','High','Shutdown','1'),('4 6 2097152','Critical','PrepareShutdown','2097152')]
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)
        for data in cases+[(x,'Critical','Shutdown','0') for x in ('','3 4','3 4 1 1','-1 1 1','1 1 09','1 1 2147483648','0 0 0','failure')]:
            raw,level,power,flags=data
            script='''state=st temp=tmp
timeout(){
    if [ "$2" = odindb-send ];then
        echo "system_state = E_SystemState_Shutdown(4)"
        echo "debug_options = 0"
        echo "temperature_status = E_TemperatureStatus_Critical(4)"
    else
        [ "$RAW" != failure ] || return 142
        echo "$RAW"
    fi
}
'''+sample
            subprocess.run(['sh'],input=script,env={**os.environ,'RAW':raw},text=True,cwd=d,check=True)
            assert 'E_TemperatureStatus_'+level+'(' in (d/'tmp').read_text()
            state=(d/'st').read_text()
            assert 'E_SystemState_'+power+'(' in state and 'debug_options = '+flags+'\n' in state
    record={'sha256':m['sha256'],'handoff':evidence,'power_and_thermal':len(cases)+8}
    (pkg.parent/'host.json').write_text(json.dumps(record,indent=2)+'\n')
    print('PASS: 69 handoffs, 12 health/thermal cases incl shutdown and fallback; identical route watcher')
if __name__=='__main__':test(Path(sys.argv[1]))
