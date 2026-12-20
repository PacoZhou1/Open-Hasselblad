"""Compare complete preprocessing; input is real but ISO is an injected test setting."""
from measure_rows import *

def build(tmp, mode, filters=D, sites=None):
    paired=OUT/'candidates/combined'
    flags=['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','-DX2V_FUSED_50_NR=1',
           '-I',filters,'-I',HERE,'-I',src,'-I',FUS,'-I',oem,'-I',SRC]
    if sites is not None:
        sites.tofile(tmp/'map.bin')
        flags+=['-DNSITES='+str(len(sites)), '-DSITE_FILE="'+str(tmp/'map.bin')+'"']
    if mode:flags+=['-fsanitize='+mode,'-fno-sanitize-recover=all']
    for case in ('before','after'):
        f=flags.copy()
        if case=='after': f[1:1]=['-DCANDIDATE','-I',paired]
        subprocess.run(f+['-DROUTE='+case,'-c',HERE/'full_route.c','-o',tmp/case],check=True)
    exe=tmp/'compare'
    subprocess.run(flags+[tmp/'before',tmp/'after',oem/'oem_spotmap.c',HERE/'full_compare.c',
        tmp/'prr_pre.c',FUS/'fused_pre.c',tmp/'observed_all.c',tmp/'observed_class.c',FUS/'reduce.c',
        '-o',exe],check=True)
    return exe

def experiment(tmp,filters=D,sites=None):
    check_source(tmp)
    frames=sorted((ROOT/'native-video/outputs').glob('source-isolated-*/*/frame-*-stride7936.raw'))
    assert len(frames)>=4
    output=dict(source_frames=len(frames),fixed_test_defects=5091 if sites is None else len(sites),
        scope='Host four workers. Replayed saved input, injected sensitivity, no encoder or device timing.')
    for mode in ('address,undefined','thread',''):
        exe=build(tmp,mode,filters,sites)
        data=subprocess.check_output([exe,'check' if mode else 'timed',*frames],timeout=90,text=True)
        a=np.array([line.split()for line in data.splitlines()],dtype=float)
        if mode:
            output[mode]=dict(exact_pairs_including_warmup=int(len(a)+len(frames)*4))
            print(mode,output[mode],flush=True)
    return a,output

def summarize_whole(table,report,dest=OUT,receiver=OUT/'candidates/combined/g50.so'):
    assert len(table)==48*report['source_frames']
    report['pairs']=int(len(table))
    report['workload']={}
    for iso in (400,6400):
        for hist in ('both',0,1):
            rows=table[table[:,1]==iso]
            if hist!='both':
                rows=rows[rows[:,2]==hist]
            assert np.sum(rows[:,3])==len(rows)//2
            ratios=rows[:,-1]/rows[:,-2]
            by_source=[]
            for fid in np.unique(rows[:,0]):
                by_source.append(round(float(np.median(ratios[rows[:,0]==fid])),4))
            report['workload'][str(iso)+'_hist_'+str(hist)]=dict(
                pairs=len(rows),median_ms=np.median(rows[:,-2:],axis=0).round(1).tolist(),
                paired_ratio_q25_q50_q75=np.percentile(ratios,[25,50,75]).round(4).tolist(),
                faster=int(np.sum(ratios<1)),by_source=by_source,
                by_order=[round(float(np.median(ratios[rows[:,3]==i])),4) for i in (0,1)])
    for result in report['workload'].values():
        result['median_ms']=[n/1e6 for n in result['median_ms']]
    report['input']=sha(dest/'pass.tsv')
    report['receiver']=sha(receiver)
    (dest/'pass.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as td:
        table,report=experiment(Path(td))
        np.savetxt(OUT/'pass.tsv',table,fmt='%d')
        summarize_whole(table,report)
        print(report['workload'])
