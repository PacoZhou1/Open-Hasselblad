from pathlib import Path
import sys,json,time
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent;F=O/'request.json';assert not F.exists(),'Never resend an existing request'
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state
p=R/'local-verification/camera-testing.lock/owner.json';o=json.loads(p.read_text());assert o['owner']=='codex-gyro-ibis-20261117';o.update(state='TESTING',active_camera_test=True);p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
r={'request_dispatched':False,'request_count':0,'forced':False,'method':'vendor public system.reboot_system'}
def save():F.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
try:
 with connect(verify_identity=False) as c:
  r['boot_before']=q(c,'cat /proc/sys/kernel/random/boot_id');r['state']=state(c);s=r['state'];assert s['mode']=='photo' and s['photo_ready'] and s['session']=='down' and s['source_pid']==0 and not s['job_kind'] and s['profile_id']=='raw_3920_2946_25'
  r['runtime']=q(c,"tr '\\000' ' ' </proc/"+str(s['supervisor_pid'])+'/cmdline');assert '/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh' in r['runtime']
  r['GUI_loader']=q(c,'grep libx2v_gui_motion /proc/$(pidof camera-gui)/maps');assert 'libx2v_gui_motion_20261117h.so' in r['GUI_loader']
  r['selector']=q(c,'ls /system/etc/x2v/x2v_product_boot_*.sh | tail -n 1');assert r['selector'].endswith('20261117q.sh')
  r['system']=q(c,'odindb-send -s system -p system_state,battery_status,temperature_status,reboot_system_active')
  for x in ['E_SystemState_Active(1)','E_BatteryStatus_Normal(0)','reboot_system_active = false']:assert x in r['system']
  assert 'E_TemperatureStatus_Low(1)' in r['system'] or 'E_TemperatureStatus_Moderate(2)' in r['system']
  r['storage']=q(c,'odindb-send -s storage -p storage_processing_counter,format_active,remove_active,export_storage_to_pc')
  for x in ['storage_processing_counter = 0','format_active = false','remove_active = false','export_storage_to_pc = false']:assert x in r['storage']
  r['error']=q(c,'odindb-send -s error -p active_error');assert 'active_error = false' in r['error']
  r['mount']=q(c,"grep ' /system ' /proc/mounts");assert ' ro,' in r['mount']
  r['ledger']=q(c,'test -e /blackbox/x2v-native-20261011/video/vot-arbitrary-preference && echo PRESENT || echo ABSENT');assert r['ledger']=='ABSENT'
  r['method_listing']=q(c,'odindb-send -s system -m reboot_system -l -i');assert 'Method: reboot_system()' in r['method_listing']
  r.update(request_dispatched=True,request_count=1,requested_at=time.time());save()
  try:r['method_reply']=c.factory_shell('timeout 5 odindb-send -s system -m reboot_system',capture_ms=6000).strip();r['acknowledged']='Ok' in r['method_reply']
  except Exception as e:r['request_exception']=repr(e)
except Exception as e:r['failure']=repr(e);raise
finally:save()
print(json.dumps({k:r.get(k) for k in ['request_dispatched','request_count','method_reply','request_exception','failure']}))
