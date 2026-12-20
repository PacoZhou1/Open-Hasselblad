"""Direct-site temporal residuals for hard vs tapered mapped-site corrections.
Compare against the *same* independent neighbour estimate in every branch.
Fit nothing to the test sequence; smoothing is local, no history or tracking."""
from daily_replay import *

def scores(raw,metadata,sites):
    y,x=np.divmod(sites.astype('i4'),3888)
    step=(y%6==3).astype('i4')*2-(y%6==1).astype('i4')*2
    t=np.where(step<0,4,2);b=np.where(step>0,4,2)
    ins=[]
    for a in raw:
        c=a[y,x].astype('i4')
        old=gap(a,y,x)
        hi=np.maximum.reduce([a[y+j,x+i]for j in (-t,0*t,b)for i in (-2,0,2) if i or np.any(j)])
        h0,h1=a[y,x-2].astype('i4'),a[y,x+2].astype('i4')
        v0,v1=a[y-t,x].astype('i4'),a[y+b,x].astype('i4')
        hor=(h0+h1+1)//2
        ver=(v0*b+v1*t+(t+b)//2)//(t+b)
        dh=np.abs(h1-h0)*(t+b)
        dv=np.abs(v1-v0)*4
        avg=np.where(t+b==4,(h0+h1+v0+v1+2)//4,(hor+ver+1)//2)
        choice=np.where(dh<dv,hor,np.where(dv<dh,ver,avg))
        ins.append(np.stack((c,hi,choice,old)))
    c,hi,target,previous=np.array(ins).transpose(1,0,2)
    delta=c-hi
    original=c-target
    definite=delta>=2048
    allow=(800<=metadata<=409600)&(hi<=1024)
    # Entirely offline alternative: replace the jump at 1024 by a
    # 1024-code linear slope, bounded by the original strong decision.
    weight=np.where(definite,1024,np.where(allow,np.clip(delta-512,0,1024),0))
    hard=np.where(definite | (allow&(delta>=1024)),0,original)
    soft=((1024-weight)*original+512)//1024
    def metrics(z):
        absolute=np.maximum(z,0)
        jumps=np.abs(np.diff(z,axis=0))
        return dict(bright_p95=round(float(np.percentile(absolute,95)),1),
                    t_p95=round(float(np.percentile(jumps,95)),1),
                    t_p99=round(float(np.percentile(jumps,99)),1),
                    jumps_over_1024=int((jumps>1024).sum()),
                    changes=int((z!=original).sum()))
    return {k:metrics(z)for k,z in [('no_new_pass',original),('strong',np.where(definite,0,original)),
                                ('hard',hard),('soft',soft)]}
def run():
    _,sites=load_map()
    output={}
    for tag in ('j24map','j25map','j30map','j30oem','g3afplain','dark'):
        d=ARCHIVE if tag=='dark' else TRIAL/tag
        iso=int(dh.tail(d/'tail')['nativeVideoISO'])
        if tag=='dark':
            r=scores(dh.frames(d/Path((d/'clip').read_text().strip()).name,548),iso,sites)
        else:
            with compact(d,12) as (p,n):
                r=scores(dh.frames(p,n),iso,sites)
        output[tag]=r
        print(tag,[(k,s['bright_p95'],s['t_p99'],s['changes'])for k,s in r.items()],flush=True)
    (DAY/'stability.json').write_text(json.dumps(output,indent=2)+'\n')
if __name__=='__main__':run()
