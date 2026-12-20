"""No launcher: exercise only the stock selectors + mocked final asset handoff.
Always keep the original 30p cases, unlike early transient QA stages."""
from test_g50 import *
import re
P=OUT.parent/'20261215z7/release'
def adapt(supervisor,session,doc):
    assert 'X2V_FPS=$FPS X2V_GUI_MODE=overlay' in supervisor
    a=supervisor.index('profile_decode() {')
    selector=supervisor[a:supervisor.index('\n}',a)+2]
    entry='        raw_3920_2946_30) CODEC=prores_raw; FPS=30;;'
    assert selector.count(entry)==1
    selector=selector.replace(entry,entry+'\n'+entry.replace('30','50'))
    table=session[session.index('FPS=$'):session.index('VIEW=isp\nPRELOAD=')]
    # 30p graph names remain adapter compatibility names in the offline G50 mock.
    starts=[m.start() for m in re.finditer(r'\n 30\)',table)]
    assert len(starts)==2
    for i in reversed(starts):
        j=table.index(';;',i)+2
        block=table[i:j].replace('\n 30)','\n 50)').replace(D30,TOKEN)
        if 'X2V_OEM_DPC_PROFILE' in block:
            block=block.replace('MODE21_D30_V1','MODE21_G50_V1')
            for key,val in dict(LIB='qa-only/g50.so',LIB_SHA=doc['binary'],
                                CONF='qa-only/view.conf',CONF_SHA=doc['config']).items():
                block,count=re.subn(r'    '+key+'=[^\n]+','    '+key+'='+val,block)
                assert count==1
        table=table[:j]+block+table[j:]
    label='        30) ep_tag='+D30+';;'
    assert session.count(label)==1
    tail=proto.extract(session.replace(label,label+'\n        50) ep_tag='+TOKEN+';;'))
    assert 'echo "$FPS" > "$LIVE/fps"' in tail
    # No IO outside a mock folder and no hardware calls.
    assert all(t not in table for t in ('setprop','exec ','timeout ','odindb-send','$('))
    body='set -uf\nETC=mock LIVE=.\n'+selector+'\nprofile_decode "$2" || exit 4\nX2V_FPS=$FPS\n'+table
    body+='\nprintf "%s %s %s %s %s %s\\n" "$FPS" "$RESIDENT" "$X2V_OEM_DPC_PROFILE" "$LIB_SHA" "$CONF_SHA" "$PROFILE"\n'
    return body,tail

def run_profiles():
    m=json.loads((P/'manifest.json').read_text())
    assert sha(P/m['package'])==m['sha256']
    with tarfile.open(P/m['package'])as pack:
        source=[pack.extractfile('payload'+m[k]).read().decode() for k in ('supervisor','session')]
    results={}
    snapped=proto.T/'trial-j'
    with tempfile.TemporaryDirectory()as tmp:
        proto.T=Path(tmp)
        for tag in ('clock','clock-map','quality5','quality5-map',
                    'quality5-source-map','quality5-shadow-map','quality5-progressive-map'):
            d=OUT/tag
            doc=json.loads((d/'receipt.json').read_text())
            assert doc['binary']==sha(d/'g50.so') and doc['config']==sha(d/'view.conf')
            assert doc['geometry']==[3888,2912,50] and doc['driver']==20
            body,tail=adapt(*source,doc)
            assert TOKEN.encode() in (d/'g50.so').read_bytes()
            def route(rate,verb='enter'):
                r=subprocess.run(['sh','-s','--',verb,'raw_3920_2946_'+str(rate)],input=body,text=True,
                                 capture_output=True,cwd=tmp,timeout=2)
                assert not r.stderr,r.stderr
                if r.returncode==4:return []
                assert r.returncode==0,r
                return r.stdout.strip().split()

            normal={n:route(n)for n in (24,25,30,50)}
            assert len(set(v[1] for v in normal.values()))==4
            assert normal[30][1]==D30 and normal[50]==['50',TOKEN,'MODE21_G50_V1',doc['binary'],doc['config'],'raw_3920_2946_50']
            assert not route(60)
            for n in (24,25,30):
                assert normal[n][3] in m['runtime'].values()
                assert normal[n][0]==str(n) and normal[n][-1]=='raw_3920_2946_'+str(n)
            rt=proto.T/'fps'
            rt.write_text('50\n')
            assert route(30,'stop')[:5]==normal[50][:5] and route(30)==normal[30]
            rt.unlink()
            count=0
            for n in (24,25,30,50):
                root=proto.T/'trial-j'/('sq'+str(n))
                root.mkdir(exist_ok=True,parents=True)
                q=json.loads((snapped/('sq'+str(n) if n!=50 else 'g3day')/'pre').read_text())
                assert q['seq_ack']==1
                for other in (n,50 if n!=50 else 30):
                    q['token']=normal[other][1]
                    (root/'pre').write_text(json.dumps(q))
                    r=proto.replay(tail,'ok',n)
                    assert r['published']==(other==n),(n,other,r)
                    count+=1
                q['token']=normal[n][1]
                (root/'pre').write_text(json.dumps(q))
                for trigger in ('late_raw','unarmed','no_isp','old_recording','stale','prompt','shutting'):
                    assert not proto.replay(tail,trigger,n)['published']
                    count+=1
            results[tag]=dict(selectors=7,replays=count,sha256=doc['binary'])
    proof=dict(source=m['sha256'],title='Selector and receiver host mock. Not a camera session.',cases=results)
    (OUT/'routes.json').write_text(json.dumps(proof,indent=2)+'\n')
    print('PASS',sum(t['selectors']+t['replays'] for t in results.values()))
if __name__=='__main__':run_profiles()
