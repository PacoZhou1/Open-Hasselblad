"""Measure local proxy files or sparse FRAME_NNNNNN.png directories.
Use one movie per take at the same resolution and rate. No camera access.
"""
import json
import sys
from itertools import chain, islice
from pathlib import Path

import cv2
import numpy as np


def images(path):
    if path.is_dir():
        for p in sorted(path.glob('FRAME_*.png')):
            yield int(p.stem.split('_')[-1]), cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        return
    reader = cv2.VideoCapture(str(path))
    try:
        index=0
        while True:
            ok, bgr=reader.read()
            if not ok:
                break
            yield index, cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            index+=1
    finally:
        reader.release()


def shift(ref, img, points):
    a, ok, _=cv2.calcOpticalFlowPyrLK(ref,img,points,None,winSize=(31,31),maxLevel=4)
    b, back, _=cv2.calcOpticalFlowPyrLK(img,ref,a,None,winSize=(31,31),maxLevel=4)
    valid=(ok.ravel()==1)&(back.ravel()==1)&(np.linalg.norm(points[:,0]-b[:,0],axis=1)<.5)
    if valid.sum()<30:
        return None
    matrix, inliers=cv2.estimateAffinePartial2D(points[valid],a[valid],method=cv2.RANSAC,
                                                 ransacReprojThreshold=.6)
    if matrix is None or inliers.sum()<30 or inliers.mean()<.5:
        return None
    center=np.array(ref.shape[::-1])*.5
    delta=matrix[:,:2]@center+matrix[:,2]-center
    return [*delta,np.arctan2(matrix[1,0],matrix[0,0]),np.hypot(*matrix[:,0]),int(inliers.sum())]


def measure(path):
    samples=[]
    unreadable=[]
    source=images(path)
    heads=list(islice(source,3))
    if not heads or any(img is None for _,img in heads):
        raise ValueError('Invalid first frames: '+str(path))
    # Some old proxies open with one dark frame. Choose a measured frame
    # close to the median of the first three means; retain all three in QA.
    means=np.array([img.mean() for _,img in heads])
    ref_index, ref=heads[int(np.argmin(abs(means-np.median(means))))]
    points=cv2.goodFeaturesToTrack(ref,600,.01,8)
    if points is None or len(points)<30:
        raise ValueError('Insufficient texture: '+str(path))
    for index, img in chain(heads,source):
        if img is None:
            raise ValueError('Unusable frame: '+str(index))
        if ref.shape!=img.shape:
            raise ValueError('Inconsistent frame sizes')
        dx=shift(ref,img,points)
        if dx is None:
            unreadable.append(index)
        else:
            samples.append([index,*dx])
    if len(samples)<3:
        raise ValueError('Insufficient measured frames: '+str(path))
    values=np.array(samples)
    result=dict(file=path.name, shape=ref.shape, measured=len(samples), missing=unreadable,
                reference=ref_index, coverage=len(samples)/(len(samples)+len(unreadable)),
                minimum_inliers=int(values[:,-1].min()), scale_span=float(np.ptp(values[:,4])),
                max_absolute_xy_px=np.max(abs(values[:,1:3]),axis=0).tolist(),
                roll_span_degrees=float(np.degrees(np.ptp(values[:,3]))),
                handheld_benefit_verified=False)
    if path.is_dir():
        result['frame_x_y_roll_scale_inliers']=samples
    else:
        steps=np.diff(values,axis=0)
        steps=steps[steps[:,0]==1]
        if len(steps):
            result['shift_step_px_p50_p95_max']=np.percentile(
                np.linalg.norm(steps[:,1:3],axis=1),[50,95,100]).tolist()
            result['roll_step_deg_p50_p95_max']=np.percentile(
                np.abs(np.degrees(steps[:,3])),[50,95,100]).tolist()
    return result


if __name__=='__main__':
    cv2.setNumThreads(2)
    print(json.dumps([measure(Path(name)) for name in sys.argv[1:]],indent=2,allow_nan=False))
