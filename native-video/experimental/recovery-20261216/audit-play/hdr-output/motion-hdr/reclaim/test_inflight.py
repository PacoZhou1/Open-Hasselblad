"""Publication fences only: keep player.writing set on the following repaint."""
from test_reclaim import old,run,receipt,STAGE,OUT,HERE,types,tempfile,Path,json
with tempfile.TemporaryDirectory(dir=OUT) as t:
    d=Path(t)
    # For host verification wait only until the serial has reached disk. This
    # leaves the real player's asynchronous writer attached until *it* joins.
    src=old.one((HERE.parent/'native.inc').read_text(),'if(!pipeline||idx==89)join_write(&v);','''
        double until=now_ms()+2000;
        while(atomic_load(&v.published)!=v.generation && !atomic_load(&v.publish_error)){
            assert(now_ms()<until);usleep(100);
        }
        assert(!idx || v.writing);
    ''')
    (d/'native.inc').write_text(src)
    class PrivateFixture:
        parents=HERE.parent.parents
        def __truediv__(self,name):
            assert name=='native.inc'
            return d/name
    namespace={**vars(old),'STAGE':STAGE,'HERE':PrivateFixture()}
    types.FunctionType(old.build.__code__,namespace)(d,'thread')
    probe=d/'probe-run';probe.mkdir()
    result=run(probe,'172827',1,True)
    result.update(candidate_sha256=receipt['sha256'],host='TSan; prior writer completed, not pre-joined')
    print(result,flush=True)
    (OUT/'inflight.json').write_text(json.dumps(result,indent=2)+'\n')
