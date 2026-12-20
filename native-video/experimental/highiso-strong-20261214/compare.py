"""Matched full-resolution noise/texture review, no changes to source images."""
import json, sys, struct, subprocess, io
from pathlib import Path
from PIL import Image, ImageCms
import numpy as np
import cv2
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'quality-20261214'))
from crossrate import compact,dh
from display_audit import XYZ
B=ROOT/'local-verification/remaining-20261214'
OUT=B/'comparison'
H,W=2912,3888
cv2.setNumThreads(4)

def photo(file):
    # A full-size 100 MP photo is expected. Do not apply EXIF rotation to
    # RAW coordinates until after checking orientations at registration.
    Image.MAX_IMAGE_PIXELS=130_000_000
    if file.suffix.lower() in ('.heic','.heif'):
        out=OUT/'decoded.tif'
        subprocess.run(['sips','-s','format','tiff',str(file),'--out',out],check=True,stdout=subprocess.DEVNULL)
        file=out
    with Image.open(file) as im:
        assert im.width*im.height<=125_000_000
        rgb=im.convert('RGB')
        if im.info.get('icc_profile'):
            desc=ImageCms.ImageCmsProfile(io.BytesIO(im.info['icc_profile']))
            rgb=ImageCms.profileToProfile(rgb,desc,ImageCms.createProfile('sRGB'),outputMode='RGB')
        exif=im.getexif().get_ifd(34665)
        info={k:str(exif.get(t,'')) for k,t in [('ISO',34855),('f',33437),('shutter',33434),('mm',37386)]}
        info.update(size=list(im.size),icc=bool(im.info.get('icc_profile')))
        return cv2.resize(np.asarray(rgb),(W,H),interpolation=cv2.INTER_AREA), info

def colour(raw,red,blue,matrix,gain):
    # One fixed algorithm for both video versions. No chroma NR or sharpening.
    rgb=cv2.cvtColor(raw,cv2.COLOR_BayerRGGB2RGB_EA)
    m=(XYZ @ np.asarray(matrix,dtype=np.float32).reshape(3,3)) @ np.diag(
        np.array([red*gain,gain,blue*gain],np.float32)/65279.)
    out=np.empty_like(rgb,dtype=np.uint8)
    for k in range(0,raw.shape[0],256):
        x=cv2.transform(rgb[k:k+256].astype('f4')-256.,m)
        np.clip(x,0.,1.,out=x)
        y=np.where(x<.0031308,12.92*x,1.055*np.power(x,1/2.4)-.055)
        out[k:k+256]=np.rint(y*255.).astype(np.uint8)
    return out

def video(folder,tag):
    with compact(folder,12) as (path,n):
        assert n==12
        tail=(folder/'tail').read_bytes()
        third=struct.unpack_from('>Q',tail,tail.rindex(b'co64')+12+16)[0]
        with path.open('rb') as h:
            h.seek(third)
            header=h.read(1024)
        i=header.index(b'prrf')-4
        assert i==0
        assert header[i+12:i+16]==b'DJI0' and struct.unpack_from('>2H',header,i+16)==(W,H)
        red,blue,*matrix,gain=struct.unpack_from('>12f',header,i+28)
        meta=json.loads((folder/'meta.json').read_text())
        assert np.allclose([red,blue],meta['wb'],atol=.0001)
        frame,=dh.frames(path,3)
        info=dict(**dh.tail(folder/'tail'),wb=[red,blue],matrix=matrix,gain=gain,
                  levels=np.percentile(frame[::6,::7],[1,10,50,90,99]).round().astype(int).tolist())
        image=colour(frame,red,blue,matrix,gain)
        return image,info
def save(tag,img,info):
    thumbnail=cv2.resize(img,(972,728),interpolation=cv2.INTER_AREA)
    for key,pixels in ((tag,img),(tag+'-thumb',thumbnail)):
        cv2.imwrite(str(OUT/(key+'.png')),pixels[:,:,::-1],[cv2.IMWRITE_PNG_COMPRESSION,2])
    (OUT/(tag+'.json')).write_text(json.dumps(info,indent=2)+'\n')
    print(tag,{k:v for k,v in info.items() if k not in ('matrix','wb')},flush=True)

if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    for tag in sys.argv[1:]:
        if tag in ('photo','photo400'):
            shots=sorted(p for p in (B/'reference').glob('B*') if p.suffix.lower() in ('.heic','.jpg','.jpeg'))
            path=shots[0] if tag=='photo400' else shots[-1]
            save(tag,*photo(path))
        else:save(tag,*video(B/tag,tag))
