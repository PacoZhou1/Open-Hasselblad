"""Disjoint fields from a real still plus synthetic frequency/orientation holdouts."""
from recover import reconstruct,repaired,render,HERE,D,mean_row,rms,cv2,np,json
from forward import mosaic,chroma,encode
import tifffile

def still():
    file=HERE.parent/'dng/evidence/real-still-3648/B0003648-raw-preserved-final.dng'
    a=tifffile.memmap(file,mode='r')
    assert a.shape==(8842,11904)
    results=[]
    for y in range(252,7860,1080):
        for x in range(208,10600,1248):
            if any(y+900>y0 and y<y0+1020 and x+1200>x0 and x<x0+1128
                   for y0,x0 in [(1380,1300),(4950,8750)]):continue
            assert y%6==x%2==0
            def plane(dx):return a[y:y+900:3,x+dx:x+1200+dx:3].astype('f4')
            values=(plane(-2)+2*plane(0)+plane(2))*.25
            raw=np.clip(np.rint((values-4096.)*(65279./(64681-4096))+256.),0,65535).astype('u2')
            old=mean_row(raw)
            blank=raw.copy();blank[5::6]=0
            new=repaired(blank)
            roi=(slice(5,-3,6),slice(52,-52))
            gt=raw[roi].astype('f4')
            err=[p[roi].astype('f4')-gt for p in (old,new)]
            changed=old[roi]!=new[roi]
            results.append(dict(x=x,y=y,n=gt.size,changed=int(changed.sum()),
                                sse=[float(np.sum(e**2,dtype='f8')) for e in err],
                                changed_sse=[float(np.sum(e[changed]**2,dtype='f8')) for e in err]))
    def gain(field):
        old,new=np.sum([r[field] for r in results],0)
        return round(float(100*(1-np.sqrt(new/old))),3)
    return dict(fields=len(results),total=sum(r['n'] for r in results),
                changed=sum(r['changed'] for r in results),rmse_gain_pct=gain('sse'),
                changed_rmse_gain_pct=gain('changed_sse'),
                worse_1pct=sum(r['sse'][1]>1.0201*r['sse'][0] for r in results),
                results=results)

def frequencies():
    # Ridges below, across and above the red/blue sampling limit.
    # Studio synthetic samples, not a measured sensor transfer function.
    y,x=np.indices((144,228),dtype='f4')
    trials=[]
    for f in [.036,.077,.113,.135,.16,.189,.219,.244,.265,.29,.33,.39,.46]:
        for angle in [0,10,20,30,45,60,75,90]:
            t=np.deg2rad(angle)
            z=.28+.21*np.sin(2*np.pi*f*(y*np.cos(t)+x*np.sin(t))+.7)
            rgb=np.repeat(z[:,:,None],3,axis=2).astype('f4')
            raw=mosaic(rgb,0,0)
            y0,c0=chroma(encode(rgb))
            p=[]
            for m in (mean_row,repaired):
                q=m(raw)
                yi,ci=chroma(render('roomnew',q,'mhc'))
                use=np.s_[10:-10,54:-54]
                p.append([rms((ci-c0)[use]),rms((yi-y0)[use])])
            trials.append(dict(f=f,angle=angle,chroma=[i[0] for i in p],luma=[i[1] for i in p]))
    return trials

if __name__=='__main__':
    data=still()
    print({k:v for k,v in data.items() if k!='results'})
    data['sine']=frequencies()
    for metric in ['chroma','luma']:
        vals=np.array([v[metric] for v in data['sine']])
        d=np.diff(vals,axis=1).ravel()
        print(metric,np.count_nonzero(d<-.1),np.count_nonzero(d>.1),'worst:',data['sine'][np.argmax(d)])
    (D/'holdouts.json').write_text(json.dumps(data,indent=2)+'\n')
