"""Check both color declarations, platform decoding, and representative decoded samples."""
import json, re, struct, subprocess as sp
import numpy as np
from render import OUT,ROOT,W,H,TAKES,MID,sha,checks
from detail import reference,ROI,source

def inspect(p,n):
    info=checks(p)
    assert int(info['nb_frames'])==n and float(info['duration'])==n/30
    with p.open('rb') as f: h=f.read(1024**2)
    tag=h.index(b'colr',h.index(b'hvcC'))
    assert h[tag+4:tag+8] in (b'nclc',b'nclx')
    assert struct.unpack_from('>HHH',h,tag+8)==(1,1,1)
    log=sp.run(['ffmpeg','-hide_banner','-loglevel','info','-nostdin','-i',p,'-map','0:v:0',
       '-c:v','copy','-bsf:v','trace_headers','-f','null','-'],stdout=sp.DEVNULL,stderr=sp.PIPE,check=True).stderr.decode()
    vui={}
    for k in ('colour_primaries','transfer_characteristics','matrix_coefficients','video_full_range_flag'):
        rows=[int(z)for z in re.findall(r'\b'+k+r'\s+[01]+\s+=\s+(\d+)',log)]
        if k=='video_full_range_flag' and not rows:continue
        assert rows and set(rows)=={0 if k=='video_full_range_flag' else 1},(k,rows[:6])
        vui[k]=[rows[0],len(rows)]
    assert 'mastering_display_colour_volume' not in log and 'content_light_level_info' not in log
    apple=sp.check_output([OUT/'verify-apple',p],text=True)
    assert 'Apple HDR: false' in apple and 'consecutive PTS: true' in apple
    print(apple,vui,flush=True)
    return dict(video=info,apple=apple,vui=vui,quicktime='1-1-1',sha256=sha(p))

def read_y(path,start,width,height):
    b=sp.check_output(['ffmpeg','-v','error','-nostdin','-ss',f'{start/30:.8f}','-threads','4',
           '-i',path,'-frames:v','1','-pix_fmt','yuv420p10le','-f','rawvideo','pipe:1'])
    assert len(b)==3*width*height
    return np.frombuffer(b,'<u2',width*height).reshape(height,width).astype('i2')
def area(a):
    x=a.astype('f4')
    return {'mae':round(float(np.abs(x).mean()),4),'mean':round(float(np.mean(x)),4),
            'p99':int(np.percentile(abs(x),99)), 'peak':int(abs(x).max())}

def compare():
    ab=OUT/'X2V-Rec709-AB.mov'
    detail=OUT/'X2V-Rec709-Detail.mov'
    report=dict()
    details=OUT/'apple-detail.json'
    r=json.loads(details.read_text()) if details.exists() else None
    report['detail']=r if r and r['sha256']==sha(detail) else inspect(detail,720)
    report['comparison']=inspect(ab,360)
    raw=json.loads((OUT/'render.json').read_text())['scenes']
    report['scenes']={}
    for take,(ox,oy),name,fid in zip(range(4),ROI,TAKES,MID):
        pos=take*90+(fid-raw[name]['first'])
        before,after=np.hsplit(reference(name)[0].astype('i2'),2)
        left,right=np.hsplit(read_y(ab,pos,2*W,H+80)[:H],2)
        r=raw[name]
        full=before-after
        heavy=full>=10
        assert heavy.sum()>=500
        stats=dict(frame=fid,pts_frame=pos,errors=[area(left-before),area(right-after)],
          rawDifference=area(full),deliveredDifference=area(left-right),
          significantPixels=int(heavy.sum()),deliveredMeanAbove10=float((left-right)[heavy].mean()),
          deliveredMeanInStable=float((left-right)[full==0].mean()),crop=[])
        assert stats['deliveredMeanAbove10']>9 and abs(stats['deliveredMeanInStable'])<1.
        for i in (0,1):
            target=source(name,ox,oy,i)[0].astype('i2')
            alt=source(name,ox,oy,1-i)[0].astype('i2')
            # Verify both repeats and catch accidental mismatches even at the first frame after a cut.
            for offset in (0,90):
                displayed=read_y(detail,take*180+i*45+offset,1920,1080)[:1008]
                same=area(target-displayed)
                other=area(alt-displayed)
                assert same['mae']<other['mae'] and same['p99']<12,(i,offset,same,other)
                stats['crop'].append(dict(new=bool(i),mae=same['mae'],other=other['mae']))
        print(name,'mean Δ',round(float(full.mean()),3),'after encode',round(float((left-right).mean()),3),
            'strongest',full.max(),'mae', [e['mae'] for e in stats['errors']],flush=True)
        report['scenes'][name]=stats
    h=np.zeros((3,2047),dtype='i8')
    for name,r in raw.items():
        for k,bins in enumerate(r['before_minus_after_Y_10bit']):
            for delta,n in bins.items():h[k,1023+int(delta)]+=int(n)
    assert h.sum()==360*W*H
    def summarize(a):
        d=np.arange(-1023,1024)
        return {'all':int(a.sum()),'no_change':float(a[1023]/a.sum()),
                'brighter':int(a[:1023].sum()),'darker':int(a[1024:].sum()),
                'mean_drop10':float(a@d/a.sum()),'biggest_drop10':int(d[a>0][-1]),
                'brightest_difference10':int(d[a>0][0]),'pct_at_least_10':100.*float(a[1033:].sum()/a.sum())}
    report['preEncode']={k:summarize(x)for k,x in zip(['all','lowMid','upper','overWhite'],[h.sum(0),*h])}
    print(report['preEncode'],flush=True)
    (OUT/'verified.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':compare()
