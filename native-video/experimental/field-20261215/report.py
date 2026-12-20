"""Public summary: no serial, photos, coordinates, raw logs or absolute paths."""
from ui_stage import HERE,WORK
import json
def load(n):return json.loads((WORK/n).read_text())
def run():
    matrix=load('matrix.json')
    assert all(load('z8/%d/check.json'%n)['noise_filtered']==matrix['z8/'+str(n)]['written'] for n in [24,25,30])
    record=dict(installed='20261215z6',temporary=load('z8/stage-proof.json')['delivery'],released=True,
        continuity=matrix,diagnostic50=load('50/pressure.json'),auto6={'actual_captures':2,'real_dng':0,
        'simulated_device_seconds':66,'pixel_sha256':load('native6/expected.json')['image']},
        host_only={'sensor_sites':load('oem-replay.json')['takes'],'stream':load('stream6/paired.json'),
                   'shell':load('20261215z8-job-cases.json')})
    (HERE/'status.json').write_text(json.dumps(record,indent=2)+'\n')
if __name__=='__main__':run()
