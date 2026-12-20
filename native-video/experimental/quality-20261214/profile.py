"""Extract on build host from the verified factory and current package, no camera writes."""
from pathlib import Path
import sys,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'high-iso-20261213'))
from oem_iq import tuning,gain,obs,at,ROOT
REF=ROOT/'releases/x2v-20261116c/files/blackbox/x2v-native-20261011/iq/hb722_reference_20261110c.bin'
def emit(out):
    f=REF.read_bytes()
    assert hashlib.sha256(f).hexdigest()=='c3332f46040ba29098abe520076bc511df78ee58238ba1c72f485af20c2e985d'
    key='ctrl_group0_noise_profile_hf'
    node=tuning['still2'].items('main_rdns')[0]
    at0=node.field(key)
    start=at0+at(at0)+4
    v=obs(tuning['still2'],'main_rdns',key)[0]
    assert v.tobytes()==f[start:start+v.nbytes]
    a=v.reshape(6,len(gain),33)[0]
    assert list(gain)==list(range(0,61,6))
    data=''.join('    {%d,%d,%d},\n'%(100<<i,row[0],row[1]) for i,row in enumerate(a))
    (out/'noise_table.h').write_text('#define X2V_TABLE_N 11u\nstatic const unsigned x2v_nr_table[][3]={\n'+data+'};\n')
if __name__=='__main__':
    emit(Path(sys.argv[1]))
