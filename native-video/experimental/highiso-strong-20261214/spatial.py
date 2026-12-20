"""Compare the same scene. Analyse each native frame before any spatial interpolation."""
import cv2,numpy as np,sys,json
from compare import OUT,W,H
cv2.setNumThreads(3)

def load(name):
    x=cv2.imread(str(OUT/(name+'.png')))
    if x is None or x.shape!=(H,W,3): raise ValueError('unexpected size')
    return x[:,:,::-1].copy()

def luminance(img):
    return cv2.transform(img.astype('f4'),np.array([[.2126,.7152,.0722]],dtype='f4'))

def alignment(base,img):
    sift=cv2.SIFT_create(nfeatures=4500,contrastThreshold=.02)
    def key(x):
        im=cv2.resize(x,(W//2,H//2),interpolation=cv2.INTER_AREA)
        return sift.detectAndCompute(cv2.cvtColor(im,cv2.COLOR_RGB2GRAY),None)
    ka,da=key(base)
    kb,db=key(img)
    pairs=cv2.BFMatcher().knnMatch(da,db,k=2)
    good=[a for a,b in pairs if a.distance<.72*b.distance]
    if len(good)<25:raise ValueError('unmatched scene')
    src=np.float32([ka[a.queryIdx].pt for a in good])*2
    dst=np.float32([kb[a.trainIdx].pt for a in good])*2
    matrix,ok=cv2.findHomography(src,dst,cv2.RANSAC,5)
    if matrix is None or int(ok.sum())<20:raise ValueError('no robust fit')
    location=cv2.perspectiveTransform(src[None],matrix)[0]
    err=np.linalg.norm(location-dst,axis=1)
    return matrix,dict(inliers=int(ok.sum()),matches=len(good),error_med_px=round(float(np.median(err[ok.ravel()>0])),2))

def cut(a,m,box):
    x,y,w,h=box
    pt=cv2.perspectiveTransform(np.float32([[[x+w/2,y+h/2]]]),m)[0,0]
    left,top=round(float(pt[0])-w/2),round(float(pt[1])-h/2)
    if left<0 or top<0 or left+w>W or top+h>H:raise ValueError((left,top))
    return a[top:top+h,left:left+w]

def band(a):
    # High-pass energy only: spatial detail and grain both count.
    k=np.array([[0,-1,0],[-1,4,-1],[0,-1,0]],np.float32)/np.sqrt(20.)
    return cv2.filter2D(a,cv2.CV_32F,k)[1:-1,1:-1]

def metrics(img):
    x=img.astype('f4')
    y=luminance(x)
    yy=band(y)
    cc=np.stack([band(x[...,0]-y),band(x[...,2]-y)],-1)
    def robust(v):return round(float(np.median(np.abs(v-np.median(v)))*1.4826),3)
    return dict(median_srgb=round(float(np.median(y)),2),luma_hf=robust(yy),chroma_hf=robust(cc),
        p5_p95=np.percentile(y,[5,95]).round(2).tolist(),clipped_black_pct=round(float(np.mean(y<=1)*100),3))

# Centres match the static furniture in the reference frame, not outside highlights.
REGIONS={'黑椅暗面':(944,1600,304,112),'地板':(1770,2160,360,195),
         '编织纹理':(1660,1410,362,316),'天花板':(320,284,340,178),'木纹':(1770,624,132,575)}
def run(tags):
    data={};imgs={tag:load(tag) for tag in tags}
    ref=imgs[tags[0]]
    for name,image in imgs.items():
        m,quality=alignment(ref,image) if name!=tags[0] else (np.eye(3),{})
        info=dict(alignment=quality,matrix=m.tolist(),areas={})
        for i,(label,rectangle) in enumerate(REGIONS.items()):
            crop=cut(image,m,rectangle)
            dest=OUT/(name+'-p'+str(i)+'.png')
            assert cv2.imwrite(str(dest),crop[:,:,::-1])
            info['areas'][label]=metrics(crop)
        data[name]=info
        print(name,quality,[(v['median_srgb'],v['luma_hf'],v['chroma_hf']) for v in list(info['areas'].values())[:4]])
    (OUT/'spatial.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':run(sys.argv[1:])
