"""Generate an aggregate field record only after fresh production boot receipts."""
from pathlib import Path
import json, sys, hashlib, datetime, shutil, tempfile
from verify_release import HERE,E,read_version
from approval_record import gate
from audit50 import check
ROOT=HERE.parents[2]
def read(path):
    return json.loads(path.read_text())
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def receipt(ver):
    b=E/ver;ds=E/'device'/ver
    m,files=read_version(ver)
    g=gate(ver)
    assert g['sha']==m['sha256']==read(b/'published.json')['sha']
    assert g['hdr_playback'] is False and m['fallback']==m['requires']=='20261215z6'
    assert m['parent_sha']==read(ROOT/'releases/x2v-20261215z6-boot/manifest.json')['sha256']
    assert not any('X2V_C4' in x or 'MotionPair' in x for x in files)
    assert b'hdrTrial' not in next(z for k,z in files.items() if k.endswith('/main.qml'))
    assert all(not m['extra'].get(n) for n in ('capture_probe','play_probe','panel_diagnostic','motion_probe'))
    summary=dict(version=ver,firmware=m['firmware'],package=m['sha256'],fallback=m['fallback'],
           prepared_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
           on_device_gate='issued',record_trigger='software',hdr_video_enabled=False,
           six_capture_requested=False,photo_restore_ratio='65:24',photo_video_test_frames=g['wide']['written'],
           source_slots_50=m['extra']['source_slots_50'],slot_timeout_ms_50=m['extra']['slot_wait_ms_50'])
    daily=[]
    for rate in ('24','25','30'):
        r=g['daily'][rate]
        assert r['high_iso_all'] and r['afc_human_bookends']
        daily.append(dict(fps=int(rate),frames=r['written'],source_frames=r['span'],
            native_continuous=True,frame_loss=0,complete_source_ids=True,high_iso_frames=r['active'],
            afc_person_before_and_after=True,seconds=round(r['written']/int(rate),4)))
    summary['standard']=daily
    runs=[]
    for name in ('50-steady-1','50-release'):
        d=ds/name;x=check(d);t=read(d/'meta.json')
        assert x['native_ids']==x['written']==x['span'] and x['continuous']
        v=read(d/'verify-bytes.json')
        assert v['indices']==[0,1,x['written']//2,x['written']-1] and len(set(v['decoded']))==4
        runs.append(dict(fps=50,seconds=x['seconds'],observed_fps=x['throughput'],native_continuous=True,
             frames=x['written'],source_frames=x['span'],native_period_max_us=x['peak_source_us'],
             video_iso=x['video_iso'],spatial_nr=False,repaired_sites_over_sequence=x['repaired'],
             input_waits=t['slot_wait_count'],input_recovered=t['slot_wait_recovered'],
             wait_max_us=t['slot_wait_max_us'],write_max_ms=t['write_ms_max'],sampled_frames=v['indices'],
             status_capture='post-stop only' if name=='50-steady-1' else 'active and saved'))
    summary['experimental_50p']=runs

    from record_check import source_counts
    accepted=read(b/'accepted.json')
    assert accepted['fresh'] and accepted['approved']==accepted['version']==ver
    assert accepted['readback']=='/blackbox/x2v-shutter-'+ver
    assert read(b/'published.json')['verified'] and not m['private_map_included']
    before=None
    boots=[]
    for mode in ('photo','video'):
        cmd=read(b/f'reboot-{mode}.json')
        proof=read(b/f'boot-{mode}.json')
        assert cmd['version']==ver and cmd['request']=='reboot_system' and cmd['reply']=='Ok'
        assert cmd['before']!=proof['boot'] and cmd['time']<proof['time']
        assert proof['passed'] and proof['fallback_verified'] and proof['system_readonly']
        assert proof['selector']==m['boot'] and proof['loader']==m['loader']
        assert proof['usb']=='rndis,mass_storage,bulk,acm' and proof['active_error']=='active_error = false'
        ui=proof['ui']
        assert proof['mode']==proof['state']['mode']==ui['mode']==mode and ui['stock']=='liveview'
        assert ui['autoPhocus'] and not ui['transition'] and not ui['modeSwitchActive']
        assert ui['phase']=='idle' and ui['profile']=='raw_3920_2946_30'
        row=dict(mode=mode,automatic_start=True,selector_verified=True,fallback_verified=True,
                 live_view=True,usb_default=True,six_ready=ui['sixReady'])
        if mode=='photo':
            assert accepted['based_on']==proof['boot'] and ui['sixReady'] and ui['session']=='down'
        else:
            assert cmd['before']==before and ui['afStatus']==3 and not ui['sixReady'] and ui['session']=='up'
            a=proof['advance']
            for key in ('raw_total','preview_seen'):assert a[key][1]>a[key][0]>0
            row.update(advance=a,afc_running=True)
        boots.append(row)
        before=proof['boot']
    summary['boots']=boots
    p=ds/'restart-30'
    r=source_counts(p)
    assert r==read(p/'checked.json') and r['rate']==30 and r['all_ids']
    assert r['span']==r['received']==r['written']>=90 and not r['events']
    summary['first_after_video_reboot']=r
    folder=b/'pb-postboot'
    early,late,exit_ui=[read(folder/(k+'.json')) for k in ['early','late','exit']]
    assert early['firstClip']==late['firstClip']==Path((p/'clip').read_text().strip()).stem
    assert early['canSeek'] and early['playbackPhase']=='playing' and late['playbackPhase']=='ended'
    assert abs(late['playPosition']-late['playDuration'])<.01 and abs(late['playDuration']-r['written']/30)<.01
    meter=late['prrMeter']
    assert meter['swaps']>0 and not meter['errors'] and not meter['interrupted']
    assert not exit_ui['gallery'] and exit_ui['playbackPhase']=='idle' and exit_ui['stock']=='liveview'
    summary['playback']=dict(clip_seconds=late['playDuration'],displayed_fps=round(meter['fps'],2),
        swaps=meter['swaps'],first_ms=meter['firstMs'],duration_ms=meter['playMs'],max_gap_ms=meter['maxGapMs'],
        seek_available=True,decode_errors=0,finished=True,returned_live=True,video_hdr=False)
    h=read(b/'handback.json')
    ui=read(b/'final-photo.json')
    assert h['approved']==accepted['readback'] and h['version']==ver
    assert h['mode']==ui['mode']=='photo' and h['session']==ui['session']=='down' and h['phase']=='idle'
    assert h['photo_ready'] and h['system_readonly'] and not h['recording']
    assert h['errors']=='active_error = false' and h['usb']=='rndis,mass_storage,bulk,acm'
    assert not ui['gallery'] and ui['stock']=='liveview' and ui['sixReady'] and not ui['prrMeter']['active']
    assert all(x in h['body'] for x in ('E_CropMode_None(0)','E_FocusModes_Afc(4)','E_DriveModes_Single(0)',
        'E_CameraKeyOption_None(0)','E_StreamGroup_Still16bit(0)','E_LiveViewState_Active(1)'))
    summary.update(handback=dict(at=h['time'],photo_idle=True,ui_ready=True,auto_phocus=ui['autoPhocus'],
        stock_keys=True,active_error=False,system_readonly=True),
        boot_approved=True,limits=[
        'Wired service restarts. No physical shutter or unplugged power-cycle on this exact package.',
        'Six-frame capture deferred by operator; entry readiness is not a successful 400 MP capture.',
        'Two indoor dim 50p runs; no daylight, long thermal soak or 50p spatial NR claim.',
        'Playback follows media time, not full source frame rate. Touch seek not manually graded.',
        'Normal video playback only. No dynamic HDR panel experiment in this package.',
        'IBIS operating state is not a measured stabilization benefit.'])
    return summary

def checksums(path):
    data=[row.split('  ',1) for row in path.read_text().splitlines()]
    pairs={k:h for h,k in data}
    assert len(pairs)==len(data) and all(len(h)==64 for h in pairs.values())
    return pairs

def archive(ver,summary):
    src=E/ver/'release'
    m=read(src/'manifest.json')
    root=ROOT/'releases'
    dest=root/('x2v-'+ver+'-field')
    tools=checksums(src/'tools.sha')
    assert set(tools)=={'activate.sh','launch.sh','manifest.json','payload.sha','preflight.sh',
                        'qa_release.sh','rates.sh','revert.sh','runtime.sha'}
    assert all(sha(src/k)==v for k,v in tools.items())
    assert checksums(src/'payload.sha')=={'payload'+k:v for k,v in m['files'].items()}
    assert checksums(src/'runtime.sha')==m['runtime']
    names=set(tools)|{'tools.sha',m['package']}
    def verified(folder):
        assert {f.name for f in folder.iterdir()}==names|{'verification.json'}
        assert all(not (folder/k).is_symlink() and sha(folder/k)==sha(src/k) for k in names)
        old=read(folder/'verification.json')
        assert dict(old,prepared_at=summary['prepared_at'])==summary
    if dest.exists():
        verified(dest)
    else:
        with tempfile.TemporaryDirectory(dir=root) as work:
            stage=Path(work)/dest.name
            stage.mkdir()
            for k in names:shutil.copy2(src/k,stage/k)
            (stage/'verification.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
            verified(stage)
            stage.rename(dest)
    return dest

if __name__=='__main__':
    if not __debug__: raise SystemExit('Run without -O: verification requires assertions.')
    if sys.argv[1:] not in (['20261216d2'],['20261216d2','--archive']):
        raise SystemExit('field_report.py 20261216d2 [--archive]')
    ver=sys.argv[1]
    out=receipt(ver)
    if '--archive' in sys.argv:print(archive(ver,out))
    print(ver,out['package'],out['playback'])
