"""Decode the complete diagnostic through LibRaw, not the TIFF writer."""
from simulate_six import OUT,tile,sample,m,tf,cv2,np,json,sys
from pathlib import Path
sys.path.insert(0,str(m.ROOT/'resources/toolchains/dng-validation-python'))
import rawpy

def verify(path):
    src=tile()
    with tf.TiffFile(path)as f:
        pg=f.pages[0]
        assert 'SYNTHETIC' in pg.tags[272].value
        offset=pg.dataoffsets[0]
    measured=0
    ngreen=0
    with rawpy.imread(str(path))as raw:
        data=raw.raw_image_visible
        h,w=data.shape
        assert (h,w)==(17482,23310)
        assert raw.white_level==64681 and raw.black_level_per_channel==[4096]*4
        assert ''.join(chr(raw.color_desc[z])for z in raw.raw_pattern.ravel())=='GRBG'
        original=np.memmap(path,dtype='<u2',mode='r',shape=(h,w),offset=offset)
        x=np.arange(w)%2048
        for y in range(0,h,64):
            block=data[y:y+64]
            assert np.array_equal(block,original[y:y+64])
            measured+=block.size
            for parity in (0,1):
                green=block[parity::2,parity::2]
                j=(np.arange(y+parity,y+len(block),2)+2)%2048
                assert np.array_equal(green,src[j[:,None],x[parity::2],1])
                ngreen+=green.size
        assert measured==407505420 and ngreen==203752710
        # Same 2x optical positions; independent, unseen central samples.
        # Each channel of the single mosaic interpolated separately.
        x=np.arange(64,1984,dtype=np.float32)
        u,v=np.meshgrid(x,x+2)
        base=sample(src,0,1)
        truth=src[v.astype(int),u.astype(int)]
        a=data[64:1984,64:1984]
        stats={}
        for label,r,col,k in [('R',0,1,0),('G',0,0,1),('B',1,0,2),('G_half',1,1,1)]:
            sl=np.s_[r::2,col::2]
            tests=[]
            for j,i in [[(0,0)],[(0,1),(1,0)],[(1,1)]][k]:
                layer=base[j::2,i::2].astype(np.float32)
                est=cv2.remap(layer,(u[sl]-2*i)/4,(v[sl]-2*j)/4,cv2.INTER_CUBIC)
                tests.append(est)
            ref=truth[:,:,k][sl].astype('float32')
            def rms(est):return round(float(np.sqrt(np.mean((est-ref)**2,dtype=np.float64))),3)
            stats[label]=dict(split_cfa_cubic_rmse=rms(np.mean(tests,axis=0)),six_rmse=rms(a[sl]))
        return dict(rawpy=rawpy.__version__,geometry=[w,h],decoded=measured,green_vs_truth=ngreen,
                    rule='Synthetic known shifts, matched CFA sites. Not real optical resolution.',metrics=stats)
if __name__=='__main__':
    result=verify(OUT/'X2V_SIMULATED_Auto6_407MP.dng')
    print(result)
    (OUT/'decoded.json').write_text(json.dumps(result,indent=2)+'\n')
