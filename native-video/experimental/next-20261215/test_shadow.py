"""C impulse tests plus a decoded dark-sequence diagnostic; report only counts."""
from g50_map import *
from measure_rows import src,oem,FUS,D,sha
def run():
    case=OUT/'quality5-shadow-map'
    meta=json.loads((case/'receipt.json').read_text())
    assert sha(case/'g50.so')==meta['binary'] and sha(HERE/'shadow.h')==meta['extra_rule']
    full,site=load_map()
    with tempfile.TemporaryDirectory()as t:
        p=Path(t)
        np.setdiff1d(full,site).tofile(p/'base')
        cmd=['clang','-std=c11','-D_DARWIN_C_SOURCE','-DX2V_FUSED_50_NR=1',
            '-Wall','-Wextra','-Werror','-O2','-fsanitize=address,undefined','-fno-sanitize-recover=all',
            '-I',case,'-I',HERE,'-I',OUT/'candidates/combined','-I',D.parent/'g50colour','-I',FIR,
            '-I',oem,'-I',FUS,'-I',src,HERE/'shadow_probe.c','-o',p/'check']
        for name,independent,weak in [('quality5-map',0,0),('quality5-source-map',1,0),('quality5-shadow-map',1,1),('quality5-progressive-map',1,1)]:
            target=OUT/name
            source=cmd.copy()
            source[source.index(case)]=target
            source[1:1]=['-DSOFT_RULE='+str(int('progressive' in name)),'-DINDEPENDENT='+str(independent),'-DWEAK='+str(weak)]
            subprocess.run(source,check=True)
            subprocess.run([p/'check',p/'base',PRIVATE],check=True)
            print(name,'22 passed',flush=True)
    print('PASS site, iso, highlights, multi-site lines and diagonal; no match falls back',flush=True)
    y,x=np.divmod(site.astype('i4'),3888)
    data=[]
    for raw in dh.frames(ARCHIVE/Path((ARCHIVE/'clip').read_text().strip()).name,548):
        delta=gap(raw,y,x)
        dy=np.where(y%6==1,-2,np.where(y%6==3,2,0))
        local=np.maximum.reduce([raw[y+j+np.where(dy==j,dy,0),x+i] for j in (-2,0,2)for i in (-2,0,2) if j or i])
        gap2=raw[y,x].astype('i4')-local
        old=delta>=2048
        independent=gap2>=2048
        new=independent|((gap2>=1024)&(local<=1024))
        data.append([delta,np.where(old,0,delta),np.where(independent,0,delta),np.where(new,0,delta)])
    v=np.array(data)
    result={'simulated_impulses':88, 'progressive':sha(OUT/'quality5-progressive-map/g50.so'),'replayed_frames':len(v),'receiver':meta['binary'],
        'assumption':'Direct site gap vs original neighbours after decoding; not pre-encode proof. Isolated lights may be indistinguishable from a spike.'}
    for i,n in enumerate(('before','original','independent','plus_shadow')):
        peaks=np.min([np.median(b,axis=0)for b in np.split(v[:,i],3)],axis=0)
        result[n]={k:int((peaks>k).sum())for k in [512,1024,2048]}
    print(result)
    (case/'shadow.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':run()
