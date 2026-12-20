"""Test the exact PRAW headers of the separate builds; retain Z8's expectations for supplemental sites."""
from oem_build import *
import tempfile
probe=(N/'shadow_probe.c').read_text()
# b is an OEM site in the real map. The additional gradual rule starts
# above ISO 3200 only, without changing the pre-existing strong rule.
probe=one(probe,'    point(b,6400,0,1200,0,0,0);','''    point(b,6400,0,1200,0,0,1);
    point(b,3200,0,1200,0,0,0);
    point(b,12672,0,1200,0,0,1);
    point(b,12672,0,1200,2,0,0);
    point(b,12672,0,1200,-2,0,0);
    point(b,12672,0,1200,2,(b/3888)%6==3?-2:2,0);
    point(b,6400,2100,3300,0,0,0);
    point(b,6400,0,400,0,0,0);
    assert(soft_weight(b,1280,256,6400)==512);
    assert(soft_weight(b,1280,256,4800)==256);
    assert(soft_weight(b,1280,256,3200)==0);
    assert(soft_weight(b,1280,256,0)==0);
    assert(soft_weight(b,1280,256,409601)==0);
    assert(soft_weight(b,2560,1536,6400)==205);
    assert(soft_weight(b,3072,2048,6400)==0);
    assert(soft_weight(b,4096,2048,6400)==1024);''')
probe=one(probe,'soft_weight(b,1792,256,6400)==0','soft_weight(b,1792,256,6400)==1024')
# A failed supplement must not be used. Restore the original table alone.
probe=one(probe,'    point(a,6400,0,1200,0,0,0);','''    f=fopen(argv[1],"rb"); assert(f&&fread(sites,4,5091,f)==5091&&!fclose(f));
    size_t hit=0;
    for(int i=0;i<5091;i++){assert(sites[i]!=a); if(sites[i]==b)hit++;}
    assert(hit==1);
    point(b,6400,0,1200,0,0,1);''')
if __name__=='__main__':
    for rate in ('24','25','30'):
        h=D/'progressive'/rate
        sig=json.loads((h/'evidence.json').read_text())
        assert sig['header']==sha(h/'progressive.h')==sha(H) and sig['product']==sha(h/f'quality{rate}.so')
    # Use the same generated-header harness and sanitizers as the reference.
    with tempfile.TemporaryDirectory(dir=N.parent)as td:
        temp=Path(td)
        (temp/'shadow_probe.c').write_text(probe)
        daily_verify.HERE=temp;daily_verify.OUT=D
        daily_verify.verify(True)
    record=json.loads((D/'progressive-tests.json').read_text())
    record['30/progressive/address,undefined']=str(probe.count('    point('))+' impulse checks + gain and map limits'
    (D/'progressive-tests.json').write_text(json.dumps(record,indent=2)+'\n')
