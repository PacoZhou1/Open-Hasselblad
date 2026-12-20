"""Read-only summary of local paired USB captures. No hardware access."""
import json
from pathlib import Path
from prepare_test import W,sha
ROOT=Path(__file__).resolve().parent
D=W/'evening'
def read(label):return json.loads((D/(label+'.json')).read_text())
def trial(label):
    record=read(label)
    ui=record['gui']; state=record['state']
    flags=dict(p.split(' = ',1) for p in record['storage'].splitlines())
    assert record['error'].startswith('active_error = false')
    assert flags==dict(export_storage_to_pc='false',ptp_mode_enabled='false',format_active='false',
                     remove_active='false',storage_processing_counter='0')
    assert not state['usb_hold'] and abs(state['uptime']-ui['up'])<=2
    assert ui['mode']==state['mode'] and state['gui_ready']
    events=ui['events']
    last=max(i for i,e in enumerate(events) if e['e']=='usb_auto_phocus')
    assert events[last]['d']['mode']=='photo'
    t=events[last]['d']['ticket']
    seen=max(i for i,e in enumerate(events[:last]) if e['e']=='stock_state' and e['d']['state']=='usb_connected')
    requested=[e for e in events[seen:last] if e['e']=='usb_decision' and e['d']['ticket']==t]
    assert requested and 'usb_chooser_probe '+t in record['log']
    back=next(e for e in events[last+1:] if e['e']=='stock_state')
    assert back['d']['state'] in ('control_screen','liveview')
    return dict(chooser_uid=requested[0]['d']['uid'],elapsed_ms=back['t']-events[seen]['t'],
                ui_processing_count=requested[0]['d']['storage'][2],native_processing_count=int(flags['storage_processing_counter']),
                acknowledged=True,ssd_export=False,ptp=False,after=back['d']['state'])

def main():
    k=read('hotplug-owner')
    assert 'CODE = 40,' in k['error'] and k['state']['usb_packet_fresh'] and k['state']['usb_hold']
    stock=trial('usbl-oem')
    plug=trial('usbl-cable')
    assert stock['chooser_uid']!=plug['chooser_uid']
    vid=read('usbl-video-cable')
    enter=read('usbl-entry')
    assert vid['gui']['stock']=='liveview' and vid['state']['source_pid']==enter['state']['source_pid']
    assert vid['state']['mode']=='video' and vid['state']['session']=='up'
    assert not any(e['e']=='usb_auto_phocus' and e['d']['mode']=='video' for e in vid['gui']['events'])
    assert vid['error'].startswith('active_error = false') and not vid['state']['usb_hold']
    assert 'export_storage_to_pc = false' in vid['storage'] and 'ptp_mode_enabled = false' in vid['storage']
    clips=[json.loads((W/n/'verdict.json').read_text()) for n in ['l30base','l30warm']]
    assert all(v['continuous'] and v['missing']==0 for v in clips)
    report=dict(date='2026-12-14',test='temporary usbl',boot='20261214h',
                trial_sha=sha((W/'usbl/qa.tar').read_bytes()),prior_k='USB pending; fresh receipt, manual ack required',
                stock_reenumeration=stock,body_replug=plug,owner_confirmed='chooser went away and body keys worked',
                video_30p=dict(oem_chooser_seen=False,auto_ack_seen=False,video_session_preserved=True,
                  owner_confirmed='normal liveview; brief haptic sensation, exact cause unproven',
                  post_replug_frames=[v['recorded'] for v in clips],missing=0,phocus_app_hosts=0))
    (ROOT/'usb-hardware.json').write_text(json.dumps(report,indent=2)+'\n')
    print('stock/cable',stock['elapsed_ms'],plug['elapsed_ms'],'ms; video replug stayed live')
if __name__=='__main__':main()
