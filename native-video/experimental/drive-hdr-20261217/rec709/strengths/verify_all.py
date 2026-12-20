"""Check delivered SDR encodings against the uncompressed, aligned samples."""
from movie import out,scr,path,inp,names,TAKES,H,W,half,sha
import json, numpy as np
import verify as qc

def inspect():
    qc.OUT=scr
    report={'movies':{},'scenes':{}}
    locked=0
    for k in range(5):
        movie=qc.inspect(path(k),360)
        assert movie['video']['height']==H+(96 if k==4 else 0)
        report['movies'][names[k]]=movie
    for i,name in enumerate(TAKES):
        meta=json.loads((out/(name+'.json')).read_text())
        assert meta['source_packets_checked']==90 and meta['bank']==sha(scr/'tone.f32')
        counts=[sum(int(v) for g in row[:2] for v in g.values()) for row in meta['y10_drop']]
        assert min(counts)==max(counts) and all(set(g)<=set(['0']) for row in meta['y10_drop'] for g in row[:2])
        locked+=counts[0]
        j=44
        source=[inp(name,k)[j,:H] for k in range(4)]
        pts=90*i+j
        decoded=[qc.read_y(path(k),pts,W,H) for k in range(4)]
        quad=qc.read_y(path(4),pts,W,H+96)
        cold=source[0]==source[3]
        hot=source[0].astype('i2')-source[3]>=32
        assert cold.any() and hot.sum()>512
        scene={'frame':pts,'unchanged':int(cold.sum()),'highlightSamples':int(hot.sum()),'images':[]}
        for k in range(4):
            y=(k//2)*(H//2+48)
            x=(k%2)*W//2
            actual=quad[y:y+H//2,x:x+W//2]
            ref=half(source[k]).astype('i2')
            drop=decoded[0]-decoded[k]
            image={'clean':qc.area(decoded[k]-source[k].astype('i2')),
                   'quad':qc.area(actual-ref),'locked_mean':float(drop[cold].mean()),
                   'highlight_ire':float(drop[hot].mean()/8.76)}
            assert abs(image['locked_mean'])<1.0 and image['clean']['mae']<6 and image['quad']['mae']<6,image
            scene['images'].append(image)
        f=[m['highlight_ire'] for m in scene['images']]
        assert all(a<b for a,b in zip(f,f[1:])),f
        print(name, np.round(f,2),flush=True)
        report['scenes'][name]=scene
    report['lockedSamples']=locked
    report['allSamples']=360*W*H
    (out/'delivery.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Protected:',locked,360*W*H)

if __name__=='__main__':inspect()
