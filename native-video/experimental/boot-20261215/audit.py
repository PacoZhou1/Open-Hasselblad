"""Build a shareable startup report without private recordings or device IDs."""
import json,hashlib,tarfile,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
LOCAL=ROOT/'local-verification/boot-20261215'
def read(f):return json.loads(f.read_text())
def summary(v):
    directory=LOCAL/v
    rel=ROOT/'releases'/('x2v-'+v+'-boot')
    receipt=read(rel/'verification.json')
    m=read(rel/'manifest.json')
    assert receipt['version']==m['version']==v
    assert receipt['package']==hashlib.sha256((rel/m['package']).read_bytes()).hexdigest()==m['sha256']
    parent='x2v-'+m['fallback']+('-controls' if m['fallback']=='20261215z' else '-boot')
    assert read(ROOT/'releases'/parent/'manifest.json')['sha256']==m['parent_sha']
    with tarfile.open(rel/m['package']) as tf:
        assert {x.name[7:]:hashlib.sha256(tf.extractfile(x).read()).hexdigest() for x in tf}==m['files']
    results=[]
    for proof in sorted(directory.glob('*-proof.json')):
        entry=read(proof)
        name=proof.name[:-len('-proof.json')]
        request=read(directory/(name+'-request.json'))
        ui=read(directory/(name+'-ui.json'))
        assert entry['boot']!=request['before']
        assert entry['selector']==m['boot'] and m['loader'] in entry['gui']
        assert entry['error']=='active_error = false'
        assert entry['state']['job_kind']=='' and not entry['state']['usb_hold']
        assert entry['timings']['usb_auto'] and not entry['timings']['active']
        if name.startswith('video'):
            assert ui['keyOverride']==ui['inputRoute']==3
            assert entry['timings']['reason']=='fresh_video_frame'
        identity=directory/(name+'-identity.json')
        if identity.exists():
            own=read(identity)
            assert own['boot']==entry['boot'] and own['pid']==entry['state']['supervisor_pid']
        owner=directory/(name+'-owner.json')
        if v=='20261215z6':
            a=read(owner)
            assert a['one'] and not a['gui_fatal'] and a['boot']==entry['boot']
            assert a['logs'].count('overlay_start pid=')==1 and 'enter_retry' not in a['logs']
            assert identity.exists()
        row=dict(case=name,**entry['timings'],verified_owner=identity.exists(),
            request_before_poweroff=request.get('mode',request.get('state',{}).get('mode')))
        row['entry_same_as_request']=row['boot_gui']==row['request_before_poweroff']
        assert row['entry_same_as_request']
        if owner.exists():row['one_gui_start']=True
        results.append(row)
    if not results and v=='20261215z1':
        results=[dict(case='video1',**read(directory/'acceptance/startup-times.json'))]
    if v=='20261215z6':
        assert {r['case']for r in results}=={'photo1','video1','handback'}
        assert read(directory/'photo-menu-ui.json')['menuEntry']
        assert read(directory/'photo-drive-ui.json')['drive']
        assert read(directory/'handback-live-ui.json')['stock']=='liveview'
        assert read(directory/'acceptance/handback.json')['usb']==read(LOCAL/'initial.json')['usb']
    return dict(version=v,rollback=m['fallback'],trials=results,
        post_boot_frames=receipt['first_postboot_clip'],
        rate_frames=[(k['fps'],k['actual']) for k in receipt['short_clips']])
if __name__=='__main__':
    print(json.dumps([summary(a) for a in sys.argv[1:]],indent=2))
