"""C25 holdout: a native 25p star-chart clip, no user device or network."""
from pathlib import Path
import struct,json,subprocess
import cv2,numpy as np
from blue import blue,D,HERE,score,chroma,rms,dh,save

def test():
    path=HERE.parents[2]/'local-verification/classonly-release-20261021/sample25.mov'
    v=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=codec_tag_string,width,height,r_frame_rate,nb_frames','-of','json',path]))['streams'][0]
    assert v['codec_tag_string']=='aprn' and v['r_frame_rate']=='25/1' and v['nb_frames']=='103'
    with path.open('rb') as f:t=f.read(1024)
    k=t.index(b'prrf')-4
    assert struct.unpack_from('>2H',t,k+16)==(3888,2912)
    r,b,*mat,g=struct.unpack_from('>12f',t,k+28)
    assert g==1.
    m=dict(wb=[r,1,b],matrix=np.array(mat).reshape(3,3).tolist())
    y,x=np.indices((520,520))
    # Source crop centre (1556,1310). Limit to inner card, no frame/housing.
    radius=np.hypot(x-260,y-260)
    ring=(radius>=15)&(radius<=132)
    inner=(radius>6)&(radius<46)
    results=[];temporal=[];last=None;count=0
    with subprocess.Popen([dh.DEC,'-v','error','-xerror','-i',path,'-pix_fmt','bayer_rggb16le',
                       '-f','rawvideo','-y','/dev/fd/1'],stdout=subprocess.PIPE) as p:
        for i in range(103):
            buf=p.stdout.read(3888*2912*2)
            a=np.frombuffer(buf,'<u2').reshape(2912,3888)[1026:1596,1242:1870].copy()
            z=blue(a,'new');count+=int(np.count_nonzero(a!=z))
            mask=np.zeros(a.shape,bool);mask[5:-4:6,33:-32:2]=True
            assert np.array_equal(z[~mask],a[~mask])
            row=[];pair=[]
            for key,bayer in [('original',a),('old',blue(a,'old')),('new',z)]:
                _,im=score(bayer,m);l,c=chroma(im)
                if i==0:save('star-'+key,im)
                residual=l-cv2.GaussianBlur(l,(0,0),2)
                diff=c-cv2.GaussianBlur(c,(0,0),2)
                row.append([rms(diff[ring]),rms(residual[ring]),rms(diff[inner]),rms(residual[inner])])
                pair.append(c[ring])
            pair=np.array(pair)
            if last is not None:temporal.append([rms(s) for s in pair-last])
            last=pair;results.append(row)
        assert not p.stdout.read(1) and p.wait()==0
    value=dict(clip=path.name,frames=103,order=['original','mean_row_blue','protected_blue'],
               metrics=['colour','luma','inner_colour','inner_luma'],changed_in_crops=count,
               median=np.round(np.median(results,0),3).tolist(),
               unregistered_pair_mean=np.round(np.mean(temporal,0),4).tolist())
    (D/'star.json').write_text(json.dumps(value,indent=2)+'\n')
    print(value)
if __name__=='__main__':test()
