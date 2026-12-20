"""Lifecycle A/B for the assembled C9 archive and this isolated candidate."""
from qt_fixture import (app,step,wait,h,qt,Player,prepare,Path,tempfile,
                        OUT,json,time,pins)


def verify(report,high=(True,False),overlay=(True,False)):
    assert report['high']==list(high) and report['overlay']==list(overlay),report
    assert report['commands'].count('motion-off')<=1
    return report


def refresh(p,candidate):
    p.begin();p.send(1);p.landed(1)
    marker=len(h.EDGES)
    step(215)
    p.w.table('3-24')
    step(645)
    original=dict(show=p.v('layerVisible'),version=p.v('version'),bright=p.v('shared'),
            shifts=h.EDGES[marker:])
    expected=[1]
    if candidate:
        assert original['version'].endswith('3-24') and original['bright'] and not original['shifts']
        assert p.stats()['tableOnly']==1 and p.stats()['shown']==1
        p.send(2);p.landed(2)
        p.w.table('3-33');step(24);p.w.table('3-31')
        p.w.statusHead(2.43)
        wait(lambda:p.v('version').endswith('3-31'))
        assert not any(e.get('event')=='updated-swap' and e['wanted'].endswith('3-33') for e in h.EVENTS)
        p.send(3);p.landed(3)
        expected.extend([2,3])
        assert not h.EDGES[marker:]
    else:
        assert not original['bright']
        assert any(r.get('event')=='leave-lut-timeout' for r in h.EVENTS)
    return dict(before_stop=original,**verify(p.finish(expected)))


def pause(p,candidate):
    p.begin();p.send(1);p.landed(1)
    assert p.w.toggle()
    marker=len(h.EDGES)
    step(225);p.w.table('3-24');step(1350)
    p.state(2,'paused',True)
    if candidate:
        p.landed(2)
        # Real player polls at 80ms; inject a slightly slower, exact heartbeat.
        before=time.monotonic()
        while time.monotonic()-before<10.45:
            step(120);p.state(2,'paused',True)
        assert p.v('landed')==2 and not h.EDGES[marker:]
        assert p.w.seekTo(3)
        step(1315)
        assert 2 in p.arr('acks')
        p.state(3,'paused',True);p.landed(3)
        assert p.w.toggle()
        p.state(4);p.send(4);p.landed(4)
        step(65);p.send(5);p.landed(5)
        assert not h.EDGES[marker:] and p.stats()['segments']==2 and p.stats()['flowMaxMs']<200
        return dict(stats=p.stats(),**verify(p.finish([1,2,3,4,5])))
    p.back()
    return verify(p.finish([1,2]))


def freeze(p,candidate):
    # No LUT change. A valid paused still must not expire on the old 10s timer.
    p.begin();p.send(1);p.landed(1)
    assert p.w.toggle()
    p.state(2,'paused',True);p.landed(2)
    start=time.monotonic()
    while time.monotonic()-start<10.4:
        step(115);p.state(2,'paused',True)
    visible=p.v('shared')
    assert visible==candidate
    return dict(visible_after_10s=visible,**verify(p.finish([1,2])))


def outage(p,candidate):
    p.begin();p.send(1);p.landed(1)
    first=len(h.EDGES)
    for n,ms in enumerate((51,212,251,800,54),2):
        step(ms);p.send(n);p.landed(n)
    assert not h.EDGES[first:]
    for n in range(7,22):p.send(n,0);step(83)
    p.back()
    assert not p.v('enabled') if candidate else p.v('enabled')
    p.send(22);step(75)
    assert p.v('loadedSource').endswith('?122') and not p.v('shared')
    assert p.w.stop();p.back()
    p.begin(False)
    p.send(23)
    if candidate:
        wait(lambda:p.v('loadedSource').endswith('?123'))
        step(120)
        assert not p.v('shared')
        report=verify(p.finish(list(range(1,7))))
        assert report['commands'].count('motion-off')==1 and report['commands'][-2:] == ['open','stop']
    else:
        p.landed(23)
        report=verify(p.finish([*range(1,7),22,23]),(True,False,True,False),(True,False,True,False))
    return report


def cold(p,candidate):
    p.w.lut('invalidated')
    p.begin();p.send(1)
    wait(lambda:p.v('shared'))
    step(235)
    assert not p.v('layerVisible')
    p.w.table('3-1')
    step(85)
    assert not p.v('layerVisible')
    p.send(2);p.landed(2)
    return verify(p.finish([1,2]))


def never(p,candidate):
    p.begin()
    for n in range(1,20):
        p.send(n,0)
        step(84)
    p.send(20);step(120)
    assert not p.v('enabled') and p.v('loadedSource').endswith('?120')
    return verify(p.finish([]),(),())


def no_table(p,candidate):
    p.w.lut('invalidated')
    p.begin();p.send(1)
    wait(lambda:p.v('shared'))
    p.back()
    p.w.table('3-1');p.send(2);step(100)
    assert not p.v('enabled')
    return verify(p.finish([1]),(True,False),())


def faults(p,which):
    p.begin();p.send(1);p.landed(1)
    if which=='lost_owner':
        p.w.globals(False)
    elif which=='rear':
        p.w.setProperty('rear',False)
    elif which=='lut':
        p.w.table('3-32')
    elif which=='wrong_table':
        p.w.table('2-12')
    elif which=='destroy':
        p.w.table('3-32')
        step(21)
        assert p.w.stop()
    elif which=='seek':
        assert p.w.seekTo(2)
        step(2250)
        assert p.v('layerVisible')
    elif which=='gain':
        (p.folder/'motion/gain-2.ppm').rename(p.folder/'gone.ppm')
        p.send(2)
    elif which=='switch':
        assert p.w.seekTo(2)
        assert p.w.nextClip()
        wait(lambda:p.v('name')=='two.mov')
    elif which=='pause_exit':
        assert p.w.toggle()
        step(210)
        assert p.v('layerVisible') and p.w.stop()
    p.back()
    if which=='gain': (p.folder/'gone.ppm').rename(p.folder/'motion/gain-2.ppm')
    p.w.setProperty('rear',True)
    p.w.table('3-1')
    p.send(3)
    if which=='switch':
        p.state(3,name='two.mov');p.send(4,name='two.mov')
    step(150)
    assert not p.v('enabled')
    return verify(p.finish([1,2] if which=='gain' else [1]))


def disabled(p,candidate):
    p.begin(False)
    p.send(1);step(180)
    assert p.v('loadedSource').endswith('?101') and not p.v('enabled')
    result=verify(p.finish([]),(),())
    assert result['commands']==['open','stop']
    return result


def run():
    gui=app()
    report=dict(pins=pins,scope='Desktop offscreen software Qt only. Real archived pairs. Injected notices, state and LUT data; no panel or hardware decoder.',qt=gui.platformName())
    for candidate in [False,True]:
        key='candidate' if candidate else 'c9'
        result=report[key]={}
        with tempfile.TemporaryDirectory(dir=OUT) as t:
            d=Path(t)
            frames=prepare(d,candidate)
            scenarios=[refresh,outage,cold,freeze]
            if candidate:scenarios.extend([disabled,never,no_table,pause])
            for fn in scenarios:
                row=fn(Player(d,frames),candidate)
                print(key,fn.__name__,row['high'],flush=True)
                result[fn.__name__]=row
            if candidate:
                for case in ('lost_owner','rear','wrong_table','lut','destroy','seek','gain','switch','pause_exit'):
                    row=faults(Player(d,frames),case)
                    print(key,case,row['high'],flush=True)
                    result[case]=row
            assert qt.QResource.unregisterResource(str(d/'local.rcc'))
    (OUT/'timing.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    run()

