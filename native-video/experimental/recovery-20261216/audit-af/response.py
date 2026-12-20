"""Offline A6 observations; no physical calibration or correction is produced."""
from itertools import permutations
import json
from pathlib import Path

import numpy as np
from scipy.integrate import cumulative_trapezoid
from motion import records

ROOT=Path(__file__).resolve().parents[4]
DATA=ROOT/'local-verification/recovery-20261216/device/20261216a6'
OLD=ROOT/'local-verification/gyro-ibis-20261117'


def interp(times, rows, queries):
    if min(queries)<times[0] or max(queries)>times[-1]:
        raise ValueError('Refuse extrapolation')
    return np.column_stack([np.interp(queries,times,a) for a in rows.T])


def rho(x,y):
    x=x-x.mean(axis=0)
    y=y-y.mean(axis=0)
    return (x*y).sum(axis=0)/np.sqrt((x*x).sum(axis=0)*(y*y).sum(axis=0))


class Take:
    def __init__(self,path):
        self.meta=meta=json.loads(path.read_text())
        def load(ext,magic,fmt):
            return np.asarray(records(path.with_suffix(ext),magic,fmt))
        base=meta['video_epoch_ns']
        imu=load('.imu',b'X2VIMU4','QQQQ6fIi')
        vf=load('.frames',b'X2VFRM2','QQQQIIII')
        p=load('.displacement',b'X2VPOS2','QQQ5x3f3xi')
        self.g=(imu[:,0]-base)*1e-9
        self.w=imu[:,4:7]
        self.accel=imu[:,7:10]
        self.angle=cumulative_trapezoid(self.w,self.g,axis=0,initial=0)
        self.ft=(vf[:,1].astype(float)-vf[0,1])*1e-6
        self.ids=vf[:,5].astype(int)
        assert len(vf)==meta['written_frames'] and len(imu)==meta['samples']
        assert np.all(np.diff(imu[:,1])==1) and np.all(np.diff(self.g)>0)
        gaps=self.ft[1:][np.diff(self.ids)!=1]
        events=[]
        if path.with_suffix('.ibis').exists():
            for ns,_,kind,cur,req,applied,_,_,why in records(
                    path.with_suffix('.ibis'),b'X2VIB1','QQ6i88s'):
                if (ns-base)>-12e9 or (cur==0 and req==1) or (kind==0 and cur==1):
                    events.append([round((ns-base)*1e-9,4), 'request' if kind else 'ack',
                                   cur, req, applied, why.rstrip(b'\x00').decode(errors='replace')])
        use=(self.g>=0)&(self.g<=self.ft[-1])
        self.info=dict(clip=path.name, frames=len(vf), position_samples=len(p),
                       gyro_std_native=self.w[use].std(0).round(7).tolist(),
                       mode_mask=meta['ibis_native_mode_mask'], gap_after_s=gaps.round(5).tolist(),
                       imu_callbacks=len(imu), events=events)
        if not len(p):
            return
        assert np.all(np.diff(p[:,1])==1) and np.all(p[:,2]>0) and np.all(p[:,0]>=p[:,2])
        self.t=(.5*(p[:,0]+p[:,2])-base)*1e-9
        self.positions=p[:,3:6]
        self.rtt=(p[:,0]-p[:,2])/1e6
        self.modes=p[:,6]
        assert np.all(np.diff(self.t)>0) and np.all(np.isfinite(self.positions))

    def delta(self,n,offset_ms):
        # Align received gyro to the midpoint of a native position request.
        # Keep every measured interval at its original irregular duration.
        times=self.t+offset_ms*.001
        valid=(times[n:]<=self.g[-1]) & (times[:-n]>=self.g[0])
        a=interp(self.g,self.angle,times[:-n][valid])
        b=interp(self.g,self.angle,times[n:][valid])
        return (np.flatnonzero(valid), b-a, (self.positions[n:]-self.positions[:-n])[valid])


def fit(take):
    best=None
    for offset in range(-30,31):
        i,u,v=take.delta(1,offset)
        fit=(take.t[i]>=7)&(take.t[i+1]<10)
        for perm in permutations(range(3)):
            x=u[fit][:,perm]
            y=v[fit]
            score=abs(rho(x,y)).mean()
            if best is None or score>best[0]:
                best=(score,offset,perm,(x*y).sum(0)/(x*x).sum(0))
    return best[1:]


def evaluate(take,model,s,e,n=1):
    offset,perm,k=model
    i,u,v=take.delta(n,offset)
    choose=(take.t[i]>=s)&(take.t[i+n]<e)
    # For longer baselines use disjoint intervals only.
    keep=np.flatnonzero(choose)[::n]
    idx=i[keep]
    dt=(take.t[idx+n]-take.t[idx])[:,None]
    a=u[keep][:,perm]*k
    b=v[keep]
    return dict(sec=[s,e], intervals=len(idx),median_ms=round(float(np.median(dt))*1000,2),
                displacement_vs_angle=rho(a,b).round(3).tolist(),
                velocity_vs_gyro=rho(a/dt,b/dt).round(3).tolist(),
                r2=(1-((b-a)**2).sum(0)/((b-b.mean(0))**2).sum(0)).round(3).tolist(),
                sigma_ratio=(b.std(0)/a.std(0)).round(3).tolist(),
                rtt_ms_median_p95=np.percentile(take.rtt[idx],[50,95]).round(3).tolist())


def pair(take,model,a,b):
    offset,perm,k=model
    ts=take.ft[[a,b]]
    delta=interp(take.g,take.angle,ts+offset*.001)
    dis=interp(take.t,take.positions,ts)
    accel=np.array([take.accel[np.abs(take.g-h)<.015].mean(0) for h in ts+offset*.001])
    angle=delta[1]-delta[0]
    return dict(zero_based=[a,b],native=take.ids[[a,b]].tolist(),sec=ts.round(5).tolist(),
                angle_native=angle.round(7).tolist(),
                accel_delta_norm=round(float(np.linalg.norm(accel[1]-accel[0])),7),
                pure_rotation_hypothesis=round(float(np.linalg.norm(np.cross(accel.mean(0),angle))),7),
                predicted=((delta[1]-delta[0])[list(perm)]*k).round(7).tolist(),
                observed=(dis[1]-dis[0]).round(7).tolist())


def analyze():
    on,off=[Take(next((DATA/f).glob('*.motion.json'))) for f in ('motion50','motion50off')]
    assert np.all(on.modes==1) and on.info['mode_mask']==2
    assert not off.info['position_samples'] and off.info['mode_mask']==1
    model=fit(on)
    offset,perm,k=model
    windows=[(0,2),(2,4),(4,7),(7,10),(10,13)]
    historical=[]
    for stem in ('064410','065441','074526'):
        h=Take(next(OLD.glob('*'+stem+'.motion.json')))
        historical.append(dict(clip=h.info['clip'],mask=h.info['mode_mask'],
                               frames=len(h.ft),samples=len(h.t),
                               max_position_gap_ms=round(float(np.diff(h.t).max()*1000),3),
                               gyro_std_native=h.w.std(0).round(7).tolist(),
                               frozen_model_r=evaluate(h,model,0,h.ft[-1])['displacement_vs_angle']))
    events=json.loads(next(OLD.glob('*033140.ibis-events.json')).read_text())
    a2=next(x['ns'] for x in events if x['kind']==0 and x['current']==2)
    hold=next(x['ns'] for x in events if x['kind']==0 and x['current']==3 and x['ns']>a2)
    # Inspect timing sensitivity, holding the axis order constant.
    best={}
    for s,e in windows:
        offsets={}
        for ms in range(-30,31):
            z=evaluate(on,(ms,perm,k),s,e)
            offsets[ms]=round(float(np.mean(abs(np.array(z['displacement_vs_angle'])))),3)
        shift=max(offsets,key=offsets.get)
        best[str(s)]=[shift,offsets[shift]]
    return dict(on=on.info,off=off.info,
                exploratory_fit=dict(fitted_seconds=[7,10],axis_order_one_based=[i+1 for i in perm],
                                     imu_receive_offset_ms=offset,raw_gain=k.round(5).tolist(),
                                     calibrated=False,handheld_benefit_verified=False),
                intervals=[evaluate(on,model,s,e) for s,e in windows],
                disjoint_four_step=[evaluate(on,model,s,e,4) for s,e in windows],
                timing_sensitivity_best_ms_and_mean_abs_r_by_start=best,
                optical_followup=[pair(on,model,a,b) for a,b in [(124,133),(125,133),(9,15)]],
                historical=historical,active2_to_hold3_ms=(hold-a2)/1e6)


if __name__=='__main__':
    print(json.dumps(analyze(),indent=2,allow_nan=False))
