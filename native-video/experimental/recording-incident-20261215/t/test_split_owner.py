"""A rotated service log must still be attributable to one real recorder."""
from audit_physical import initial_owner
import tempfile,json
from pathlib import Path

def test():
    base=dict(owner=17,supervisor=13,start='77411',boot='run-1',loaded='test-build')
    old=dict(base,sequence=1,fullpress='1',key='0 6 3',marker='X2V_CAPTURE owner=17 isolated=1\nX2V_RESIDENT setup rc=0 token=T\n')
    new=dict(base,trimmed=True,fullpress='1',shutter='2')
    state=dict(source_pid=17,supervisor_pid=13)
    body='X2V_RESIDENT shutter press=1 (forwarded)\nX2V_RESIDENT shutter press=2 (forwarded)\n'
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)/'body';d.mkdir()
        def invoke(header,process,events):
            (d.parent/'before-trim.json').write_text(json.dumps(header))
            (d/'process.json').write_text(json.dumps(process))
            return initial_owner(d,events,state)
        assert invoke(old,new,old['marker']+body)==(17,'current_log')
        assert invoke(old,new,body)==(17,'same_boot_process_before_rotation')
        errors=0
        for record,updates in [(old,{'key':'0 2 3','sequence':2,'fullpress':'2','marker':old['marker']*2}),
            (new,{'boot':'run-2','owner':18,'supervisor':11,'start':'77412','loaded':'foreign','trimmed':False,'fullpress':'0','shutter':'4'})]:
            for k,v in updates.items():
                a,b=old.copy(),new.copy()
                (a if record is old else b)[k]=v
                try:invoke(a,b,body)
                except AssertionError:errors+=1
                else:raise RuntimeError('unexpected allowance: '+k)
        for extra in ('X2V_CAPTURE_ENTRY refused','X2V_RESIDENT setup rc=22',old['marker']*2):
            try:invoke(old,new,body+extra)
            except AssertionError:errors+=1
            else:raise RuntimeError('conflicting receiver')
        print('PASS 2 valid cases and %d rejected mixed or incomplete cases'%errors)
if __name__=='__main__':test()
