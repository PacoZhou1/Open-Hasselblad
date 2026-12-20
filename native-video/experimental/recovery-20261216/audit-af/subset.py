"""Read nine local ProRes RAW samples. No reconstructed clip timing is used."""
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.ndimage import map_coordinates
from scipy.optimize import least_squares

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from ibis_sample import green

DATA=HERE.parents[3]/'local-verification/recovery-20261216/device/20261216a6/motion50'
INDEX=(114,124,125,129,133,138,372,383,399)


def rounded(x):
    return np.asarray(x).round(5).tolist()


def blur(y,s):
    return cv2.GaussianBlur(y,(0,0),s)


def align(ref,other,lo=1800,hi=50000,base=400,mode='row',similarity=False,
          leave_out=-1,split=False):
    """Fit local translation or test a similarity model in the one visible corner.

    Leave native clip and black levels out of the residual, estimate a nuisance
    gain per row in log space. All returned displacements are in 3888-wide pixels.
    """
    a,b=(np.log(np.maximum(frame.astype('f8')-base,50)) for frame in (ref,other))
    y,x=np.nonzero((ref>lo)&(ref<hi))
    use=(x>10)&(y>10)&(y//16!=leave_out)
    x,y=x[use],y[use]
    rows=y if mode=='row' else np.zeros_like(y)
    train=(x//4)%2==0 if split else np.ones_like(x,dtype=bool)
    n=np.bincount(rows[train],minlength=len(ref))
    valid=n[rows]>=3
    train&=valid

    def residual(v):
        xx=x+v[0]
        yy=y+v[1]
        if similarity:
            xx=xx+((x-120)*v[3]-(y-105)*v[2])*.01
            yy=yy+((y-105)*v[3]+(x-120)*v[2])*.01
        delta=map_coordinates(b,[yy,xx],order=1)-a[y,x]
        means=np.bincount(rows[train],delta[train],minlength=len(ref))/np.maximum(n,1)
        return delta-means[rows]

    initial=np.zeros(4 if similarity else 2)
    fitted=least_squares(lambda v:residual(v)[train],initial,
                         loss='soft_l1',f_scale=.02,xtol=1e-5,max_nfev=40)
    if not fitted.success:
        raise ValueError(fitted.message)
    v=fitted.x
    test=valid&~train if split else train
    report=dict(local_px=rounded(v[:2]*2),training_samples=int(train.sum()),
                evaluated=int(test.sum()),median_abs_log_error=round(float(np.median(
                    np.abs(residual(v)[test]))),6),condition=round(float(np.linalg.cond(fitted.jac)),3))
    if similarity:
        # Model: local shift, tiny rotation and scale around (120,105).
        # This extrapolation is for sensitivity testing, NOT a motion estimate.
        u,w,r,s=v
        report.update(unstable_center_px=rounded([2*(u-r*6.23+s*8.52),2*(w+r*8.52+s*6.23)]),
                      approximate_rotation_rad=round(float(r*.01),7))
    return report


def dark(ref,other):
    out=[]
    for scale in (1,2,4,8,16):
        z=[]
        for img in (ref,other):
            roi=img[240:1420,30:-30]
            band=blur(roi,scale)-blur(roi,2*scale)
            z.append((band-band.mean(1)[:,None]).ravel())
        out.append([scale, round(float(np.corrcoef(*z)[0,1]),4)])
    # Horizontal derivative removes additive horizontal bands. Large shifts
    # toward the search boundary and disagreement among tiles mean rejection.
    def gradients(img):
        sm=blur(img,8)
        return sm[:,2:]-sm[:,:-2]
    a,b=gradients(ref),gradients(other)
    tiles=[]
    for j in (245,640,1035):
        for i in (25,495,965,1435):
            window=b[j:j+390,i:i+470]
            pattern=a[j+14:j+376,i+14:i+456]
            grid=cv2.matchTemplate(window,pattern,cv2.TM_CCOEFF_NORMED)
            y,x=np.unravel_index(np.argmax(grid),grid.shape)
            tiles.append([int(2*(x-14)),int(2*(y-14)),round(float(grid[y,x]),4),
                          round(float(grid[y,x]-grid[14,14]),5)])
    return dict(bandpass_scale_green_cells_and_r=out,
                search_limit_px=28,tiles_dx_dy_peak_gain_over_zero=tiles,
                boundary_peaks=sum(max(abs(x),abs(y))==28 for x,y,_,_ in tiles))


def analyze(frames):
    original=json.loads((DATA/'optical.json').read_text())['frames']
    report={}
    edge={}
    for idx,(sha,img) in frames.items():
        if original[str(idx)]:
            assert original[str(idx)]['sha']==sha
        edge[idx]=blur(img[:220,:250],1.4)
        report[idx]=dict(sha256=sha,median=round(float(np.median(img)),1),
                         fraction_gt63000=round(float(np.mean(img>63000)),6))
    ref=edge[124]
    obs=edge[133]
    for idx in INDEX:
        report[idx]['local_shift_px']=align(ref,edge[idx])['local_px']
    nominal=align(ref,obs)
    reverse=align(obs,ref)
    changes=[]
    extrapolations=[]
    for lo,hi in ((1200,52000),(1800,50000),(2500,40000),(6000,23000)):
        for base in (260,340,430,510):
            changes.append(align(ref,obs,lo,hi,base)['local_px'])
            variant=align(ref,obs,lo,hi,base,similarity=True)
            extrapolations.append([lo,hi,base,*variant['unstable_center_px'],
                                   variant['median_abs_log_error']])
    jackknife=[align(ref,obs,leave_out=i)['local_px'] for i in range(11)]
    yy,xx=np.mgrid[:220,:250]
    tests=[]
    for dx,dy in ((-3,0),(0,2.4),(1,3.5),(-1.4,-4.8),(.25,.25)):
        shifted=map_coordinates(obs,[yy-dy,xx-dx],order=3,mode='nearest')
        delta=np.subtract(align(ref,shifted)['local_px'],nominal['local_px'])
        tests.append([dx*2,dy*2,*rounded(delta),round(float(np.linalg.norm(
                      delta-[dx*2,dy*2])),5)])
    indirect={}
    for k in INDEX:
        if k not in (124,133):
            indirect[k]=rounded(np.add(report[k]['local_shift_px'],align(edge[k],obs)['local_px']))
    def bounds(rows):
        return rounded([np.min(rows,axis=0),np.max(rows,axis=0)])
    return dict(reference=124,target=133,raw_dimensions=[3888,2912],
                frame_order=list(INDEX),frames=report,
                local_translation_px_only=nominal,reverse=reverse,
                held_out_global_gain=align(ref,obs,split=True,mode='uniform'),
                held_out_row_gain=align(ref,obs,split=True),
                indirect_via_frame=indirect,brightness_model_sensitivity_px=bounds(changes),
                leave_one_row_block_out_px=bounds(jackknife),
                known_additional_shift_xy_recovered_xy_error_px=tests,
                similarity_lo_hi_base_unreliable_center_dx_dy_log_error=extrapolations,
                dark=dark(frames[124][1],frames[133][1]),
                full_frame_motion_verified=False,handheld_gain_verified=False)


if __name__=='__main__':
    cv2.setNumThreads(2)
    frames=dict(zip(INDEX,green(DATA/'frames-subset.mov',len(INDEX))))
    print(json.dumps(analyze(frames),indent=2,allow_nan=False))
