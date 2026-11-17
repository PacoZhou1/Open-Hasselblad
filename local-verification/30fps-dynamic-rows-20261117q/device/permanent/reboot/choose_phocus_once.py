from pathlib import Path
import sys,json,time
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent;F=O/'phocus-choice.json';assert not F.exists(),'No duplicate USB-choice action'
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state,adb
r={'Cross_sent':False,'source_started':False,'path':'ErrorUsbConnected.qml Cross->doAckError same Phocus button'}
def save():F.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
def gui(c,label):
 q(c,'echo diagsnapshot'+str(time.time_ns())+' >/blackbox/x2v-native-20261011/gui-cmd');time.sleep(.6)
 q(c,'cp /tmp/x2v-product/gui-state.json /blackbox/x2v-permanent-20261117q/phocus-GUI.json;chmod 644 /blackbox/x2v-permanent-20261117q/phocus-GUI.json')
 g=json.loads(adb('exec-out','cat','/blackbox/x2v-permanent-20261117q/phocus-GUI.json'));(O/(label+'-GUI.json')).write_text(json.dumps(g,ensure_ascii=False,indent=2));return g
try:
 with connect(verify_identity=False) as c:
  r['before_state']=state(c);s=r['before_state'];assert s['mode']=='photo' and s['source_pid']==0 and s['session']=='down'
  r['before_error']=q(c,'odindb-send -s error -p active_error,current_error');r['before_GUI']=gui(c,'phocus-before');r['before_storage']=q(c,'odindb-send -s storage -p storage_processing_counter,format_active,remove_active,export_storage_to_pc')
  for x in ['storage_processing_counter = 0','format_active = false','remove_active = false','export_storage_to_pc = false']:assert x in r['before_storage']
  if 'active_error = false' in r['before_error']:r['action']='SKIPPED already cleared'
  else:
   assert 'CAT = 5' in r['before_error'] and 'CODE = 40' in r['before_error'] and r['before_GUI']['stock']=='usb_connected','Only exact USB40 dialog may be acknowledged'
   r['Cross_sent']=True;r['dispatched_at']=time.time();save()
   r['Cross_reply']=q(c,'/system/bin/inject-keypress -k Cross -t 100;echo CROSS_RC:$?');assert 'CROSS_RC:0' in r['Cross_reply'] and 'Invalid key' not in r['Cross_reply']
  deadline=time.monotonic()+9
  while True:
   r['after_error']=q(c,'odindb-send -s error -p active_error,current_error');r['after_GUI']=gui(c,'phocus-after')
   if 'active_error = false' in r['after_error'] and r['after_GUI']['stock']!='usb_connected':break
   assert time.monotonic()<deadline,'USB40 not cleared; no second key or generalized ack'
   time.sleep(.5)
  r['after_storage']=q(c,'odindb-send -s storage -p storage_processing_counter,format_active,remove_active,export_storage_to_pc');assert 'export_storage_to_pc = false' in r['after_storage']
  r['health']=q(c,'odindb-send -s system -p system_state,temperature_status,screen_idle_timeout');assert 'E_TemperatureStatus_Low' in r['health'] and 'screen_idle_timeout = 0' in r['health']
  r['lease']=q(c,'cat /blackbox/x2v-native-20261011/keepawake.lease;date +%s');r['after_state']=state(c);assert r['after_state']['photo_ready'] and r['after_state']['source_pid']==0 and not r['after_GUI']['modeSwitchActive']
 r.update(status='PASS Phocus choice acknowledged; safe photo health',connection='released')
except Exception as e:r.update(status='FAIL stop; no source',error=repr(e),connection='released');raise
finally:save()
print(json.dumps({k:r.get(k) for k in ['status','Cross_sent','Cross_reply','health','connection']}))
