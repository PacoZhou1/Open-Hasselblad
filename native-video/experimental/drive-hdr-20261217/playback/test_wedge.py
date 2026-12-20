"""Equal 8x/4x footprints: separate curve switching from spatial detail."""
import json,tempfile
from pathlib import Path
import numpy as np
from test_native_players import BASE,H,W,pb,Player,down,reference,diff,transition,digest


def wedge():
    # Invert the player 709 matrix once to make known display-primary colours.
    # Metadata gain 32 places a linear peak of 24 well below CFA clipping.
    m=np.ones(12,'f4')
    m[2:11]=np.linalg.inv(pb.TO_709).ravel();m[11]=32
    levels=np.concatenate([np.linspace(0,1,164,endpoint=False),
        np.linspace(1,4,150,endpoint=False),np.linspace(4,12,84,endpoint=False),np.linspace(12,24,88)])
    colors=np.array([[1,1,1],[1,.12,.08],[.12,1,.08],[.08,.12,1],[1,.64,.08],[.7,.34,1],[1,.7,.3]])
    design=levels[None,:,None]*colors[np.arange(H//8)%len(colors),None,:]
    code=np.rint(256+design*65279/32).astype('u2')
    assert code.max()<64512
    taps=code.repeat(4,axis=0).repeat(4,axis=1)
    a=np.zeros((H,3968),'u2')
    for j,k in enumerate([0,1,1,2]):a[(j//2)::2,(j%2):W:2]=taps[...,k]
    return a,m,levels,code


def measure(players):
    raw,meta,x,code=wedge()
    out={}
    for key,p in players.items():
        a,b,g,n=p.paint(raw,meta)
        motion=[z.copy() for z in [a,b,g] if z is not None]
        full=p.paint(raw,meta,4)
        assert n==full[3]==0
        assert np.array_equal(motion[0],down(full[0]))
        row=dict(sdr_equal=True,sdr_ramp=motion[0][0,:,0].tolist())
        if p.hdr:
            for j in (1,2):
                assert diff(motion[j],down(full[j]))['max']<=1
            rec=np.power(motion[1]/255.,2.2)*np.exp2(motion[2]/255.*4)
            orig=rec[0,:,1]
            row.update(peak_full=orig.round(5).tolist(),base=motion[1][0,:,1].tolist(),
                       gain=motion[2][0,:,1].tolist(),switch8=[
                       diff(motion[j],down(full[j])) for j in (1,2)])
        out[key]=row
    assert out['P']['sdr_ramp']==out['R']['sdr_ramp']
    sdr=np.array(out['P']['sdr_ramp'])
    hdr=np.array(out['R']['peak_full'])
    assert np.min(np.diff(sdr))>=0 and np.min(np.diff(hdr))>=0
    assert np.array_equal(sdr[x<=.5],np.array(out['D2']['sdr_ramp'])[x<=.5])
    assert hdr[-1]<16 and hdr[-1]>14
    return dict(exposure=x.round(7).tolist(),samples=out,
        levels={key:{key2:len(np.unique(np.array(row[field])[x>=limit]))
            for key2,field,limit in ([('SDR_above_one','sdr_ramp',1.)]+
              ([('HDR_above_twelve','peak_full',12.),('HDR_above_sixteen','peak_full',16.)] if 'peak_full' in row else []))}
            for key,row in out.items()})


def run():
    with tempfile.TemporaryDirectory(dir=BASE) as t:
        d=Path(t)
        players={key:Player(tag,d/key,enabled) for key,tag,enabled in
                [('P','P',True),('R','R',True),('D2','P',False),('C9','R',False)]}
        try:
            result=measure(players)
            result.update(scope='Synthetic fixed 8x8 neutral + colour tiles, no clipped source, identity RGB matrix. 4 EV reconstruction in P3 linear, not panel light.',
                binaries={tag:digest(BASE/tag/'release-player') for tag in ('P','R')})
            print(result['levels'])
            (BASE/'ramp.json').write_text(json.dumps(result,separators=(',',':'))+'\n')
        finally:
            for p in players.values():p.lib.finish()


if __name__=='__main__':
    run()

