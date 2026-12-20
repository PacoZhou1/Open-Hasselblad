"""Read-only acceptance for a controls-only package. Never publish from a desktop test."""
import json,sys,hashlib,tarfile,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'quality-20261214'))
from accept import clock,parse
def check(ok,msg):
    if not ok:raise ValueError(msg)
def load(p):return json.loads(p.read_text())
def hash256(b):return hashlib.sha256(b).hexdigest()
def offline(folder):
    b=load(ROOT/'BASELINE.json')
    prev=load(ROOT/b['release']/'manifest.json')
    m=load(folder/'manifest.json')
    check(m['requires']==m['fallback']==b['version']==prev['version'],'not current baseline')
    arc=folder/m['package']
    check(hash256(arc.read_bytes())==m['sha256'],'package')
    with tarfile.open(arc) as f:
        files={k:f.extractfile('payload'+k).read() for k in m['files']}
        check(len(f.getnames())==len(files),'unexpected tar entries')
    check({k:hash256(v) for k,v in files.items()}==m['files'],'payload')
    inherited={k:v for k,v in prev['runtime'].items() if 'libx2v_quality' in k or '/x2v_prr_play_' in k}
    check(len(inherited)==4 and m['player'] in inherited and set(inherited).isdisjoint(files),'player/recording replaced')
    check(m['runtime']=={**inherited,**{k:v for k,v in m['files'].items() if k not in (m['boot'],m['stub'])}},'dependency set')
    check(all(k not in prev['runtime'] and k not in prev['files'] for k in files),'overwrites old version')
    return m

def fields(path):
    return dict(x.split(' = ',1) for x in path.read_text().splitlines() if ' = ' in x)
def route(path):
    f=fields(path)
    policy=re.fullmatch(r'policy=(\d+) drive=6',path.read_text().splitlines()[0])
    check(policy and not (int(policy[1]) & 2097152),'fast photo policy')
    for k,val in {'drive_mode':'SlowBurst(6)','focus_mode':'Afc(4)','forward_input_events':'Override(3)',
        'live_view_state':'Active(1)','do_exposure_active':'false'}.items():
        check(f[k].split('_')[-1]==val,k)
    check(int(re.search(r'(\d+)\)?$',f['enabled_focus_modes'])[1])&4,'AF-C unavailable')
    return f['af_status']
def clip(target):
    meta=load(target/'meta.json')
    fps=meta['fps']; n=meta['frames']
    check(n>=60 and fps in (24,25,30) and meta['fourcc']=='aprn','incomplete metadata')
    timing=clock(target,meta)
    mov=parse(target)
    check(mov['fps']==fps and mov['frames']==n,'MOV samples')
    check(not any(meta.get(k,0) for k in ['raw_gap_before_id','raw_gap_after_id','prepare_failure_code','slot_wait_timeout']),'source or preparation gap')
    check(timing['ok'],'source duration mismatch')
    if fps==30:
        check(timing['ids_checked'],'no D30 source ids')
        header,*rows=map(json.loads,(target/'frames.jsonl').read_text().splitlines())
        check(header['committed']==n and not header['overflow'] and all(
            f['commit']==1 and f['prepare_rc']==0 and i==f['callback_index'] for i,f in enumerate(rows)),'incomplete D30 records')
        check(rows[-1]['source_us']-rows[0]['source_us']==meta['source_span_raw'],'wrong clip')
        check(all(20000<b['source_us']-a['source_us']<47000 for a,b in zip(rows,rows[1:])),'D30 cadence')
    return timing

def validate(folder,ev):
    m=offline(folder)
    check((ev/'runtime-test').read_text().strip()=='READY','test runtime')
    check((ev/'sha.qa').read_bytes()==(folder/'runtime.sha').read_bytes(),'wrong build')
    check((ev/'qa-done').read_text().strip()=='PASS','missing successful trial')
    out={}
    for fps in [30,25,24]:
        p='rate'+str(fps)+'-'
        read=lambda fn:load(ev/(p+fn+'.json'))
        s=read('entry')
        check(s['mode']=='video' and s['session']=='up' and s['backend_ready'] and not s['usb_hold']
              and s['profile_id']==f'raw_3920_2946_{fps}' and s['source_pid']>1,'wrong stream')
        orig,end=(read(t) for t in ('idle','saved'))
        meta=read('video')
        check(end['preview_seen']>orig['preview_seen']>0 and end['encoder_ready'] and not end['error'],'preview or encoder')
        check(all(end[k]==meta['frames'] for k in ('seen','copied','submitted','harvested','written')),'incomplete processing')
        check(meta['fps']==fps and end['source_span_raw']==meta['source_span_raw'],'wrong sidecar')
        af=[route(ev/(p+s)) for s in ['focus','end-focus']]
        check('E_AutoFocusStatus_RunningCont(3)' in af,'AF-C inactive')
        check(re.search(r'X2V_DPC apply .*rc=0 .*mapped=[1-9]',(ev/(p+'dpc')).read_text()),'baseline DPC')
        d=ev/str(fps)
        check(load(d/'meta.json')==meta and (d/'clip').read_text()==(ev/(p+'clip')).read_text(),'clip binding')
        out[fps]={'af':af,'clock':clip(d)}
    f=load(ev/'final-photo.json')
    check(f['mode']=='photo' and f['photo_ready'] and f['session']=='down'
          and f['profile_id']=='raw_3920_2946_30' and not f['source_pid'],'photo restore')
    a,b=map(fields,(ev/'before.exp',ev/'after.exp'))
    check(a==b and 'AperturePriority(1)' in b['exp_mode'] and b['sv_selected']=='32766','exposure restore')
    result=dict(version=m['version'],package_sha256=m['sha256'],rates=out,exposure_after=b,
                physical_buttons=False,reboot_checked=False)
    (ev/'acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
if __name__=='__main__':
    print(json.dumps(validate(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
