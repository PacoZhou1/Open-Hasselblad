"""Same-frame offline player/DCTL audit on the three new partial MOV copies.

Only writes the owned offline-display evidence directory. compact() receives an
owned symlink mirror because its temporary files normally live beside the input.
No source media, camera access, app settings, or public build outputs are written.
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from verify_display import ROOT, OUT, HERE, build, digest_file, digest_array
from evidence_guard import derive

sys.path[:0]=[str(HERE.parent),str(HERE.parent.parent/'full50-20261214')]
from movie_prefix import compact
from candidate import PLAYER, phase_order, shoulder
import verify_player
from display_audit import XYZ, encode

ROOM=ROOT/'local-verification/remaining-20261214'
DEST=OUT/'room'
W,H=3888,2912
DEC=ROOT/'local-verification/false-colour-20261110/decoder/ffmpeg'


def metadata(path,offset):
    with path.open('rb') as f:
        f.seek(offset)
        b=f.read(128)
    assert b[4:8]==b'prrf'
    return np.array(struct.unpack_from('>12f',b,28),dtype='f4')


def linear(raw,p):
    def blocks(v): return v.reshape(H//4,2,W//4,2).mean(axis=(1,3),dtype='f4')
    r,g1,g2,b=[blocks(raw[y::2,x::2]) for y in range(2) for x in range(2)]
    rgb=np.stack([r,(g1+g2)*.5,b],-1)
    cam=XYZ@p[2:11].reshape(3,3)
    return np.ascontiguousarray(np.einsum('...i,ji->...j',
        (rgb-256.)/65279.*[p[0]*p[11],p[11],p[1]*p[11]],cam,optimize=False),dtype='f4')


def pct(a): return round(float(np.mean(a))*100,5)


def below_ceiling_colours(new,guard):
    # Deliberately bright multi-channel sources. None has near-ceiling evidence;
    # unlike mono-primary tests, these exercise the old partial-fade heuristic.
    rng=np.random.default_rng(1214)
    vals=rng.integers(12000,64512,(128,4),dtype='<u2')
    vals[:3]=[[60000,62000,59000,40000],[40000,62000,60000,59000],[60000]*4]
    raw=np.hstack([np.tile(v.reshape(2,2),(2,2)) for v in vals])
    p=np.array([1.,1.]+[0.]*9+[2.],dtype='f4')
    rgb=np.stack([vals[:,0],(vals[:,1].astype(float)+vals[:,2])*.5,vals[:,3]],-1)
    ref=encode(shoulder((rgb-256.)*2./65279.))
    a=new(raw,p)[0]; b=guard(raw,p)[0]
    before=abs(a.astype('i2')-ref); after=abs(b.astype('i2')-ref)
    assert after.max()<=1 and before.max()>2
    return dict(cases=len(vals),max_source_code=int(vals.max()),
                original_C_max_delta_from_proportional_code=int(before.max()),
                optional_guard_max_delta_from_proportional_code=int(after.max()),
                original_C_pixels_changed_over_2code=int((before.max(-1)>2).sum()),
                optional_guard_pixels_changed_over_2code=int((after.max(-1)>2).sum()))


def assess(raw,p,old,new,dctl,guard):
    lin=linear(raw,p)
    original=digest_array(raw)
    a=old(raw,p); b=new(raw,p); c=encode(dctl(lin)); e=guard(raw,p)
    expect=encode(shoulder(lin,phase_order(raw)))
    err=int(abs(b.astype('i2')-expect).max())
    assert err<=1,err
    assert original==digest_array(raw)
    cells=raw.reshape(H//4,4,W//4,4)
    hi=cells.max(axis=(1,3)); lo=cells.min(axis=(1,3))
    ph=phase_order(raw)
    clear=hi<.98*65279+256
    masks={'all_sites_more_than_2pct_headroom':clear,
           'display_clip_with_all_sites_headroom':(lin.max(-1)>1)&clear,
           'some_phase_mean_near_top':ph[...,3]>=65408,
           'partial_phase_clip_with_other_phase_headroom':(ph[...,3]>=65408)&(ph[...,0]<.98*65279+256),
           'all_phase_means_near_top':ph[...,0]>=65408,
           'all_sites_near_top':lo>=65408,
           'some_source_near_top':hi>=65408,
           'display_peak_over_one':lin.max(-1)>1,
           'C_DCTL_max_delta_gt2':np.max(abs(b.astype('i2')-c),-1)>2}
    details={}
    for name,mask in masks.items():
        entry=dict(area_pct=pct(mask),count=int(mask.sum()))
        if mask.any():
            entry['source_cell_range_p5_p50_p95']=np.percentile((hi.astype('i4')-lo)[mask],[5,50,95]).tolist()
            entry['rgb_median']={key:np.median(v[mask],axis=0).tolist()
                                 for key,v in [('baseline',a),('C_player',b),('DCTL',c),('evidence_guard',e)]}
            entry['range_p5_p95']={key:np.percentile(np.ptp(v[mask],axis=-1),[5,95]).tolist()
                                    for key,v in [('baseline',a),('C_player',b),('DCTL',c),('evidence_guard',e)]}
        details[name]=entry
    white={key:pct((v.min(-1)==255)&clear) for key,v in [('baseline',a),('C_player',b),('DCTL',c)]}
    safe_diff=int(abs(b.astype('i2')-c)[clear].max())
    evidence_diff=int(abs(e.astype('i2')-c)[clear].max())
    assert evidence_diff<=1
    fully_near=ph[...,0]>=65408
    assert np.array_equal(e[fully_near],b[fully_near])
    low=lin.max(-1)<=.625
    assert np.max(abs(a.astype('i2')-b)[low])==0
    assert np.max(abs(a.astype('i2')-c)[low])<=1
    return dict(bayer_sha256=original,wb=p[:2].tolist(),gain=float(p[-1]),
                C_float_reference_max_error_code=err,white_with_margin_pct=white,
                C_DCTL_max_delta_code_in_more_2pct_headroom=safe_diff,
                evidence_DCTL_max_delta_code_in_more_2pct_headroom=evidence_diff,
                evidence_full_phase_clip_matches_C=True,
                below_knee_C_bit_exact=True,below_knee_DCTL_within_1_code=True,
                masks=details),[a,b,c,e],hi,lo


def sheet(name,views):
    font='/System/Library/Fonts/Hiragino Sans GB.ttc'
    title=ImageFont.truetype(font,22); sub=ImageFont.truetype(font,16)
    im=Image.new('RGB',(2010,455),'#f3f4f2'); d=ImageDraw.Draw(im)
    d.text((16,10),name+'  /  同一解码首帧 · 相同白平衡、矩阵、片内增益',font=title,fill='#203d33')
    for j,(label,a) in enumerate(zip(['基线硬剪','机内 C 候选（含 CFA 去色保护）','成片 DCTL（保线性 RGB 比例）','可选 C：近顶证据门控'],views)):
        x=16+j*500
        d.text((x,46),label,font=sub,fill='#203d33')
        im.paste(Image.fromarray(a).resize((486,364),Image.Resampling.LANCZOS),(x,75))
    im.save(DEST/(name+'-display.png'))


def run(name,old,new,dctl,guard):
    src=ROOM/name
    mirror=DEST/(name+'-source')
    mirror.mkdir(exist_ok=True)
    paths=[src/x for x in ['clip','tail','size','meta.json']]+list(src.glob('*.part'))
    hashes={str(p.relative_to(ROOT)):digest_file(p) for p in paths}
    for p in paths:
        link=mirror/p.name
        if not link.exists(): link.symlink_to(p)
    tail=(src/'tail').read_bytes(); i=tail.index(b'co64')
    n=struct.unpack_from('>I',tail,i+8)[0]
    offsets=struct.unpack_from('>'+str(n)+'Q',tail,i+12)
    part=next(src.glob('*.part'))
    reports=[]
    with compact(mirror,12) as (movie,count):
        assert count==12
        process=subprocess.Popen([str(DEC),'-v','error','-xerror','-threads','4','-i',str(movie),
              '-frames:v','12','-fps_mode','passthrough','-pix_fmt','bayer_rggb16le',
              '-f','rawvideo','-y','/dev/fd/1'],stdout=subprocess.PIPE)
        for idx in range(count):
            data=process.stdout.read(W*H*2)
            assert len(data)==W*H*2
            if idx not in [0,5,11]:continue
            raw=np.frombuffer(data,dtype='<u2').reshape(H,W)
            p=metadata(part,offsets[idx])
            report,views,hi,lo=assess(raw,p,old,new,dctl,guard)
            report['frame_index']=idx
            reports.append(report)
            if idx==0:
                sheet(name,views)
                # Compact false-colour source-code headroom map, no source edits.
                mask=np.zeros((*hi.shape,3),'u1')+30
                mask[hi<.98*65279+256]=[48,155,106]
                mask[(hi>=.98*65279+256)&(lo<65408)]=[238,176,46]
                mask[lo>=65408]=[220,60,65]
                Image.fromarray(mask).save(DEST/(name+'-headroom.png'))
        assert not process.stdout.read(1) and process.wait()==0
    assert hashes=={str(p.relative_to(ROOT)):digest_file(p) for p in paths}
    return dict(source_folder=str(src.relative_to(ROOT)),immutable_source_sha256=hashes,
                decoded_complete_prefix_samples=12,assessed_frames=reports)


def main():
    DEST.mkdir(parents=True,exist_ok=True)
    # Redirect helper-owned binaries to this exclusive output directory.
    verify_player.OUT=DEST
    old=verify_player.compile_player('room-baseline',PLAYER/'src')
    candidate=ROOT/'local-verification/dr-curve-20261214/player/src'
    assert digest_file(candidate/'display_shoulder.h')==digest_file(HERE.parent/'display_shoulder.h')
    new=verify_player.compile_player('room-C-candidate',candidate)
    scalar=verify_player.compile_player('room-C-scalar',candidate,True)
    lights=verify_player.colour_lights(old,new,scalar)
    variant=DEST/'evidence-guard-src'
    derivation=derive(candidate,variant)
    guard=verify_player.compile_player('room-evidence-guard',variant)
    guard_scalar=verify_player.compile_player('room-evidence-guard-scalar',variant,True)
    guard_lights=verify_player.colour_lights(old,guard,guard_scalar)
    quick=verify_player.quickcheck(old,guard,guard_scalar)
    bright_colours=below_ceiling_colours(new,guard)
    dctl=build()
    results={name:run(name,old,new,dctl,guard) for name in ['roomref','roomnew','roomfir']}
    out=dict(scope='Offline partial-MOV prefix decode; processed encoded Bayer is not native sensor saturation proof.',
             reference_photo='local-verification/remaining-20261214/reference/B0004389.JPG',
             reference_is_not_registered_or_a_linear_DR_reference=True,
             C_source_sha256=digest_file(ROOT/'local-verification/dr-curve-20261214/player/src/prr_view.c'),
             C_shoulder_sha256=digest_file(HERE.parent/'display_shoulder.h'),
             dctl_sha256=digest_file(HERE/'X2V_Linear709_Shoulder.dctl'),
             C_synthetic_colour_lights=lights,
             optional_evidence_guard=dict(derivation=derivation,synthetic=quick,
                                          colour_lights=guard_lights,below_ceiling_colours=bright_colours),
             results=results)
    (DEST/'comparison.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    for name,r in results.items():
        q=r['assessed_frames'][0]
        print(name,'white',q['white_with_margin_pct'],'near-top',
              {k:v['area_pct'] for k,v in q['masks'].items()},flush=True)


if __name__=='__main__':main()
