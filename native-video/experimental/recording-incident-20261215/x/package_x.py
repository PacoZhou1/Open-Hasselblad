"""One targeted D30 row-kernel delta. Reuse W's tested C24/C25 receivers."""
from pathlib import Path
import sys,json,shutil,tempfile,os
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'w'))
sys.path.insert(0,str(HERE.parent/'rows'))
import bench
import make_receiver as base
import package_w as w
from make_receiver import one,compile_one,hook
t=w.t
OUT=base.OUT.parent/'x'
V='20261215x'
def compile_rows():
    assert not (OUT/'staged').exists()
    result=json.loads((base.OUT/'receivers.json').read_text())
    OUT.mkdir(exist_ok=True)
    P=bench.P
    for key in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[key]=str(base.ROOT/'local-verification/dr-curve-20261214'/key.lower())
    selected=[item for item in bench.variants() if item[0]=='plain4']
    (_,noise,rows),=selected
    assert noise==(P/'noise.h').read_text()
    assert '#pragma clang loop unroll_count(4)' in rows
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        shutil.copyfile(base.t.HERE/'owner.h',tmp/'owner.h')
        # Quoted includes in fused_nr.h resolve relative to the including
        # file, so stage an identical header beside the optimized row kernel.
        shutil.copyfile(P/'fused_nr.h',tmp/'fused_nr.h')
        (tmp/'nr_rows.h').write_text(rows)
        r=compile_one(tmp,30,hook,tmp,('unsetenv',))
        assert r['source']==result['rates']['30']['source']
        assert r['product']!=result['rates']['30']['product']
        r['row_sha256']=base.sha(tmp/'nr_rows.h')
        result['rates']['30']=r
        shutil.copyfile(tmp/'quality30.so',OUT/'quality30.so')
    for rate in ('24','25'):
        p=base.OUT/f'quality{rate}.so'
        assert result['rates'][rate]['product']==base.sha(p)
        shutil.copyfile(p,OUT/p.name)
    (OUT/'receivers.json').write_text(json.dumps(result,indent=2)+'\n')

def payload():
    files,m=w.payload()
    sess=m['session']
    for rate in ('24','25'):
        new=f'/system/lib64/libx2v_quality{rate}_20261215x.so'
        existing=new.replace('20261215x','20261215w')
        files[existing]=files.pop(new)
        m['runtime'][existing]=m['runtime'].pop(new)
        files[sess]=one(files[sess],new.encode(),existing.encode())
    m['runtime'][sess]=t.sha(files[sess])
    files[m['stub']]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+t.hashes(m['runtime'])+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+t.M['stub']+'\nfi\nexec /system/bin/sh '+m['supervisor']+'\n').encode()
    m['files']={k:t.sha(b) for k,b in files.items()}
    return files,m

def main():
    compile_rows()
    t.V=V;t.G=t.G.replace('20261215t',V);t.R=t.R.replace('20261215t',V)
    t.OUT=OUT;t.payload=payload
    p=t.pkg;p.payload=payload;p.installers=t.installers
    p.OUT=OUT/'release';p.B=OUT;p.V=V;p.G=t.G
    with tempfile.TemporaryDirectory() as td:
        p.HERE=Path(td)
        for name in ('rates.sh','revert.sh'):
            text=(base.OUT/'release'/name).read_text().replace('20261215w',V)
            if name=='rates.sh':
                text=one(text,'    grep -Fq "/system/lib64/libx2v_quality', '''    tag=20261215w
    if [ "$rate" = 30 ]; then tag=20261215x;fi
    grep -Fq "/system/lib64/libx2v_quality''')
                text=one(text,'_20261215x.so" /proc/"$pid"/maps','_$tag.so" /proc/"$pid"/maps')
            (p.HERE/name).write_text(text)
        p.build()
if __name__=='__main__':main()
