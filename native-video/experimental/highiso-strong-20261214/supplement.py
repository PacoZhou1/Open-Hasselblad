"""Produce a camera-local optional data file, independently of the common library."""
from pathlib import Path
import struct, shutil, tempfile, ctypes as ct
import sys,json,subprocess,os
from body_map import learn,dh,B,HERE
from cached import compile_case
from make import one,sha,OEM

MAP='/blackbox/x2v-qa-1214h30/trial/supplement.bin'
def hash64(words):
    value=14695981039346656037
    for i in words:value=((value^int(i))*1099511628211)&0xffffffffffffffff
    return [value&0xffffffff,value>>32]
def encode(short,extra):
    head=[0x31564358,1,3888,2912,len(short),len(extra),*hash64(short),*extra]
    return struct.pack('<'+str(len(head)+2)+'I',*head,*hash64(head))

def test(short,extra):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        wrapper=d/'wrap.c'
        wrapper.write_text('#include "body_map.h"\nint apply(uint32_t *a,size_t *n,const char *p) {return x2v_local_load(a,n,p);}\n')
        so=d/'wrap.dylib'
        subprocess.run(['clang','-O2','-shared','-std=c11','-Werror','-Wall','-Wextra','-I',HERE,'-I',OEM,wrapper,'-o',so],check=True)
        fn=ct.CDLL(str(so)).apply
        fn.argtypes=[ct.POINTER(ct.c_uint32),ct.POINTER(ct.c_size_t),ct.c_char_p]
        fn.restype=ct.c_int
        p=d/'map.bin'
        def one_case(data,valid=0):
            if data is not None:p.write_bytes(data)
            sites=(ct.c_uint32*32768)(*short)
            n=ct.c_size_t(len(short))
            rc=fn(sites,ct.byref(n),os.fsencode(p))
            if valid:
                assert rc==valid and n.value==len(short)+valid and sites[:n.value]==sorted([*short,*extra])
            else:
                assert rc<=0 and sites[:n.value]==short and not any(sites[n.value:])
        one_case(None)
        payload=encode(short,extra)
        one_case(payload,len(extra))
        for data in [payload[:-1],payload[:-4],payload+b'x',b'',bytes(777),
                    encode(short[1:]+short[:1],extra),encode(short,[short[0]]),
                    encode(short,[0]),encode(short,[3888*2+3]),encode(short,[3888*2912]),
                    encode(short,extra[::-1]),encode(short,[*extra,extra[-1]])]:
            one_case(data)
        for i in range(0,len(payload),4):
            b=bytearray(payload);b[i]^=2;one_case(bytes(b))
        print('Checked id, length, phase, bounds, duplicate, order and corruption; exact merge',len(extra))
def map_install(base,out,fps):
    old=B/'fir'/str(fps)
    for f in old.glob('*.h'):shutil.copyfile(f,out/f.name)
    shutil.copyfile(HERE/'body_map.h',out/'body_map.h')
    t=(old/'resident.c').read_text()
    t=one(t,'#include "oem_spotmap.h"','#include "oem_spotmap.h"\n#include "body_map.h"')
    t=one(t,'    if (err) dpc_count=0;',f'''    if (err) dpc_count=0;
    size_t factory_count=dpc_count;
    int extra=x2v_local_load(dpc_sites,&dpc_count,"{MAP}");
    fprintf(stderr,"X2V_DPC supplement base=%zu additions=%d effective=%zu\\n",factory_count,extra,dpc_count);''')
    t=one(t,'X2V_DPC_MODE,err,dpc_count,(unsigned)','X2V_DPC_MODE,err,factory_count,(unsigned)')
    (out/'resident.c').write_text(t)
if __name__=='__main__':
    short=json.loads((dh.PRIV/'col-projected.json').read_text())[0]
    extra=sorted(learn())
    test(short,extra)
    folder=B/'private'
    folder.mkdir(mode=0o700,exist_ok=True)
    output=folder/'supplement.bin'
    if output.exists():assert output.read_bytes()==encode(short,extra)
    else:
        with output.open('xb') as f:f.write(encode(short,extra))
        output.chmod(0o600)
    for fps in [30,25,24]:
        compile_case(fps,'local',map_install)
