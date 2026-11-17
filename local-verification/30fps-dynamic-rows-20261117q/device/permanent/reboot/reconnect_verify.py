from pathlib import Path
import sys,json,time,subprocess,traceback
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));sys.path.insert(0,str(R/'local-verification'))
from device_ops import connect,q,state,adb
import keepawake
r={'source_started':False,'global_wake_acquired':False,'forced':False}
def save():(O/'post-reboot.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
def ready():
 p=subprocess.run(['adb','-s','123456789ABCDEF','get-state'],capture_output=True,text=True,timeout=3);return p.returncode==0 and p.stdout.strip()=='device'
try:
 with connect(verify_identity=False) as c:
  m=sys.modules['factory_transport'];m.REPLY_ROUTE_PREFIXES.add(bytes.fromhex('03 00 05 08 0f'));r['FW']=m.format_parameter_value(27,c.read_parameter(27).value);assert '1.3.16.2' in r['FW']
  r['usb_before']=q(c,'getprop sys.usb.config');assert r['usb_before'] in ['rndis,mass_storage,bulk,acm','rndis,mass_storage,bulk,acm,adb']
  if not r['usb_before'].endswith(',adb'):r['enable_ADB_reply']=c.factory_shell(m.FACTORY_ENABLE_USB_ADB_RUNTIME,capture_ms=2500).strip()
 end=time.monotonic()+8
 while not ready():
  assert time.monotonic()<end,'ADB did not enumerate';time.sleep(.2)
 with connect(verify_identity=False) as c:
  r['boot_id']=q(c,'cat /proc/sys/kernel/random/boot_id');assert r['boot_id']!=json.loads((O/'request.json').read_text())['boot_before']
  r['uptime']=q(c,'cat /proc/uptime');r['state']=state(c);s=r['state'];assert s['mode']=='photo' and s['session']=='down' and s['source_pid']==0
  r['health']=q(c,'odindb-send -s error -p active_error,current_error;odindb-send -s system -p temperature_status,system_state');assert 'E_SystemState_Active(1)' in r['health'] and any(x in r['health'] for x in ['E_TemperatureStatus_Low','E_TemperatureStatus_Moderate'])
  k=json.loads(keepawake.STATE.read_text());assert k['active'] and k['host_pid']==2146
  old=q(c,"tr '\\000' ' ' </proc/"+str(k['camera_pid'])+'/cmdline 2>/dev/null;true');adb('shell','echo '+str(int(time.time())+120)+' >'+keepawake.LEASE)
  if keepawake.SCRIPT not in old:
   adb('push',R/'local-verification/keepawake-device.sh',keepawake.SCRIPT);k['camera_pid']=keepawake.launch_watchdog(c)
  r['release_debug_lock']=keepawake.release_debug_lock(c);q(c,'odindb-send -s system -p screen_idle_timeout -- 0');r['screen_idle']=q(c,'odindb-send -s system -p screen_idle_timeout');assert r['screen_idle'].endswith('= 0')
  k.update(boot_id=r['boot_id'],verified_at=time.time(),screen_idle_timeout=0,wake_lock_held=False,wake_reply=r['release_debug_lock']);keepawake.STATE.write_text(json.dumps(k,indent=2)+'\n');r['keepawake']=k
  r['watchdog_cmd']=q(c,"tr '\\000' ' ' </proc/"+str(k['camera_pid'])+'/cmdline');assert keepawake.SCRIPT in r['watchdog_cmd'];r['lease']=q(c,'cat '+keepawake.LEASE+';date +%s')
  r['selector']=q(c,'ls /system/etc/x2v/x2v_product_boot_*.sh | tail -n 1');assert r['selector'].endswith('20261117q.sh')
  r['runtime']=q(c,"tr '\\000' ' ' </proc/"+str(s['supervisor_pid'])+'/cmdline');assert '/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh' in r['runtime']
  r['GUI_loader']=q(c,'grep libx2v_gui_motion /proc/$(pidof camera-gui)/maps');assert 'libx2v_gui_motion_20261117h.so' in r['GUI_loader']
  r['mount']=q(c,"grep ' /system ' /proc/mounts");assert ' ro,' in r['mount'];r['space']=q(c,'stat -f -c "%a %S" /system')
  r['chain_hashes']=q(c,'sha256sum /system/etc/x2v/x2v_product_boot_20261117q.sh /system/etc/x2v/x2v_video_supervisor_20261117q.sh')
  token='diagsnapshot'+str(time.time_ns());q(c,'echo '+token+' >/blackbox/x2v-native-20261011/gui-cmd');time.sleep(.65)
  q(c,'cp /tmp/x2v-product/gui-state.json /blackbox/x2v-permanent-20261117q/post-reboot-GUI.json;chmod 644 /blackbox/x2v-permanent-20261117q/post-reboot-GUI.json');r['GUI']=json.loads(adb('exec-out','cat','/blackbox/x2v-permanent-20261117q/post-reboot-GUI.json'));(O/'GUI.json').write_text(json.dumps(r['GUI'],ensure_ascii=False,indent=2))
  r['wake']=q(c,'cat /sys/power/wake_lock');assert 'x2v-debug-session' not in r['wake'] and 'x2v-video-recording' not in r['wake']
  r['status']='PASS Q boot and health' if 'active_error = false' in r['health'] and r['GUI']['mode']=='photo' and not r['GUI']['modeSwitchActive'] else 'BLOCKED native error or GUI requires actual user choice'
 r['connection']='released';save()
except Exception as e:r.update(status='FAIL',error=repr(e),traceback=traceback.format_exc(),connection='released');save();raise
print(json.dumps({k:r.get(k) for k in ['status','boot_id','runtime','health','lease','connection']}))
