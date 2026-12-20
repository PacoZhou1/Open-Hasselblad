"""Drive the real static and motion image paths using scheduled offscreen input."""
import json,time,tempfile,shutil
from pathlib import Path
import numpy as np
from qt_fixture import app,h,step,wait,qt,Player,prepare,OUT,sha,pins
from test_compact import build,footage,ARCHIVE
from test_timing import verify
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest

CLIP='174240'
ROWS=[r for r in ARCHIVE['frames'] if r['clip']==CLIP]


def stage(folder,images,trial,compressed):
    packets=prepare(folder,trial)
    for n,row in enumerate(ROWS[:89],1):
        for tag in ('sdr','base','gain'):
            src=images/f'{CLIP}-{tag}-{n}.ppm'
            b=src.read_bytes()
            if tag=='gain':
                restored=b'P6'+b[2:15]+np.frombuffer(b[15:],np.uint8).repeat(3).tobytes()
                assert sha(restored[15:])==row[tag]
                if not compressed:b=restored
            else:
                assert sha(b[15:])==row[tag]
            (folder/f'motion/{tag}-{n}.ppm').write_bytes(b)
    return packets


def feed(p,n):
    # The RGB source remains available from the same generation on fallback.
    target=p.folder/f'bank{(100+n)%4}.ppm'
    tmp=target.with_suffix('.pending')
    shutil.copyfile(p.folder/f'motion/sdr-{n}.ppm',tmp)
    tmp.replace(target)
    p.send(n,frame=ROWS[n-1]['index'])
    if n%6==0:p.state(n)


def play(folder,packets,mode):
    p=Player(folder,packets)
    p.begin()
    t0=time.perf_counter()
    feed(p,1)
    p.landed(1)
    first=round(1000*(time.perf_counter()-t0),2)
    marker=len(h.EDGES)
    t0=time.perf_counter()
    target=t0
    for n in range(2,90):
        if mode=='paired':
            if n%2==0:target+=1/15
        else:
            target+=1/30
        ms=round((target-time.perf_counter())*1000)
        if ms>0:step(ms)
        feed(p,n)
        if mode=='tables' and n in (14,48):p.w.table('3-24' if n==14 else '3-31')
    p.landed(89)
    if mode=='tables':wait(lambda:p.v('version').endswith('3-31'))
    assert not h.EDGES[marker:],h.EDGES[marker:]
    stats=p.stats()
    elapsed=round(1000*(time.perf_counter()-t0),2)
    assert stats['shown']<=stats['loaded']<=stats['accepted']==89 and not stats['rewind']
    assert stats['shown']+stats['miss']==89
    assert p.w.isActive() and p.w.activeFocusItem() is not None
    QTest.mouseClick(p.w,Qt.LeftButton,Qt.NoModifier,QPoint(p.w.width()-54,p.w.height()-40))
    p.back()
    result=verify(p.finish(range(1,90)))
    assert result['commands']==['open-hdr','stop']
    return dict(mode=mode,first_ms=first,elapsed_ms=elapsed,
                high=result['high'],overlay=result['overlay'],acks=len(result['acks']),
                stop_via_gallery=True,stats=stats)


def run():
    gui=app()
    summary=dict(scope='Host software Qt, desktop event timing only. Input pacing by design. No GPU, panel, or hardware-decoder speed claim.',
                 pins=pins,qt=gui.platformName(),cases=[])
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        d=Path(work)
        images=d/'images';images.mkdir()
        summary['native']=build(d)
        summary['source']=footage(d,CLIP,keep=images)
        for label,candidate,compressed in [('c9',False,False),('guard',True,False),('guard_p5',True,True)]:
            folder=d/label
            folder.mkdir()
            packets=stage(folder,images,candidate,compressed)
            for mode in ['paced','paired','tables']:
                row=play(folder,packets,mode)
                s=row['stats']
                print(label,mode,s['accepted'],s['loaded'],s['shown'],s['maxGap'],s.get('paced'),flush=True)
                summary['cases'].append(dict(variant=label,**row))
            assert qt.QResource.unregisterResource(str(folder/'local.rcc'))
    (OUT/'flow.json').write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':
    run()

