"""Compare independently re-decoded camera frames with the confirmed LUT."""
import sys,json
from pathlib import Path
import numpy as np
import cv2
from verify_afternoon import E, V as PAIRS, DEST, sha
sys.path.insert(0,str(Path(__file__).parents[1]/'audit-hdr/stream'))
from card_geometry import project,read_luts

def compare(v):
    folder=E/v
    cubes,meta=read_luts()
    lut=cubes['mp_pb_hdr'][meta['mp_pb_hdr']['levels'].index(180)]
    result=[]
    for day,idx,n,old in [(144643,184,8,'wood184-hard'),(174240,149,None,'lake149-hard'),(172827,1167,5,'path1167-hard')]:
        pair=PAIRS/old
        hdr=json.loads(next(pair.glob('ready-*.json')).read_text())
        assert hdr['source'].endswith('_%s.mov'%day) and hdr['frameIndex']==idx
        receipt=json.loads((folder/('diag-pause-%d.json'%day)).read_text())
        monitor=receipt['hdrTable']
        assert monitor['active'] and monitor['state']=='liveview' and monitor['detached']
        assert abs(monitor['head']-2.9565)<.001 and abs(receipt['playPosition']*30-idx)<.01
        camera=folder/f'readback-{day}-{idx}.png'
        report,_=project(camera,pair/hdr['base'],pair/hdr['gain'],monitor['head'],lut)
        report.update(capture=day,frame=idx,serial=receipt['hdrSeen'],table=monitor['key'],
                      deviceBase=sha(pair/hdr['base']),deviceGain=sha(pair/hdr['gain']))
        if n:
            delta=cv2.absdiff(cv2.imread(str(camera)),cv2.imread(str(E/'20261216c1'/f'card-{n}.png')))
            report['photo_window_host_decode']=dict(exact=float((delta==0).mean()),max=int(delta.max()))
        print(day,idx,report['rounded_max'],report['alpha_mismatches'],report['over_one_count'])
        result.append(report)
    (folder/'readback.json').write_text(json.dumps(result,indent=2)+'\n')
    assert all(x['rounded_max']<=1 and not x['alpha_mismatches'] for x in result)
if __name__=='__main__':compare(sys.argv[1])
