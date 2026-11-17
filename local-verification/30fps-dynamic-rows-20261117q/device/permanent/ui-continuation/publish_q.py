from pathlib import Path
import sys,json,time
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state,adb
C='/blackbox/x2v-permanent-20261117q';r={'reboot':'NOT RUN','authorization':'root existing permanent installation and completed required checks'}
ui=json.loads((O/'ui-report.json').read_text());assert ui['player_progress_PASS']
g=json.loads((O/'photo-return-GUI.json').read_text());assert g['stock']=='liveview' and g['mode']=='photo' and not g['modeSwitchActive'] and not g['gallery'] and not g['playing']
assert all(x['status']=='PASS' for x in json.loads((O.parent/'three-rate-recording-validation.json').read_text())['recordings'].values())
s='#!/system/bin/sh\nsh '+C+'/scripts/publish.sh >'+C+'/publish.log 2>&1\nr=$?\nprintf \'{"exitcode":%s}\\n\' "$r" >'+C+'/publish-done.json\nchmod 644 '+C+'/publish.log '+C+'/publish-done.json\n'
(O/'async-publish.sh').write_text(s)
try:
 with connect(verify_identity=False) as c:
  r['before']=state(c);assert r['before']['photo_ready'] and r['before']['source_pid']==0 and r['before']['session']=='down'
  r['before_health']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state');assert 'active_error = false' in r['before_health'] and 'E_TemperatureStatus_Low' in r['before_health']
  adb('push',O/'async-publish.sh',C+'/async-publish.sh');pid=q(c,'toybox nohup setsid sh '+C+'/async-publish.sh >'+C+'/publish-launch.log 2>&1 & echo $!');assert pid.isdigit()
 deadline=time.monotonic()+100
 while True:
  b=adb('exec-out','cat',C+'/publish-done.json')
  try:r['done']=json.loads(b);break
  except Exception:pass
  assert time.monotonic()<deadline,'Publish bounded deadline; retain stage and read actual selector before any further action';time.sleep(2)
 b=adb('exec-out','cat',C+'/publish.log');(O/'publish.log').write_bytes(b);assert r['done']['exitcode']==0 and b'PUBLISHED_Q_BOOT_RUNTIME_ALREADY_Q' in b,b
 with connect(verify_identity=False) as c:
  r['final_state']=state(c);s=r['final_state'];assert s['mode']=='photo' and s['photo_ready'] and s['session']=='down' and s['source_pid']==0 and s['profile_id']=='raw_3920_2946_25' and s['duration_limit_seconds']==300
  r['selector']=q(c,'ls /system/etc/x2v/x2v_product_boot_*.sh | tail -n 1');assert r['selector'].endswith('20261117q.sh')
  r['boot_sha']=q(c,'sha256sum /system/etc/x2v/x2v_product_boot_20261117q.sh');assert r['boot_sha'].startswith('5961e287647da32e0dd13a41056d15764182073fdfdc00d9e062d47679031347')
  r['runtime']=q(c,"tr '\\000' ' ' </proc/"+str(s['supervisor_pid'])+'/cmdline');assert '/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh' in r['runtime']
  r['GUI_loader']=q(c,'grep libx2v_gui_motion /proc/$(pidof camera-gui)/maps');assert 'libx2v_gui_motion_20261117h.so' in r['GUI_loader']
  r['space']=q(c,'stat -f -c "%a %S" /system');a,z=map(int,r['space'].split());r['available_bytes']=a*z;assert a*z>=131072
  r['mount']=q(c,"grep ' /system ' /proc/mounts");assert ' ro,' in r['mount']
  r['health']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state,screen_idle_timeout');assert 'active_error = false' in r['health'] and 'E_TemperatureStatus_Low' in r['health']
  r['lease']=q(c,'cat /blackbox/x2v-native-20261011/keepawake.lease;date +%s');r['wake_active']=q(c,'cat /sys/power/wake_lock');r['boot_id']=q(c,'cat /proc/sys/kernel/random/boot_id')
 r['status']='PASS PUBLISHED; reboot NOT RUN';r['connection']='released'
except Exception as e:r.update(status='FAIL',error=repr(e));raise
finally:(O/'publication-report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
p=R/'local-verification/camera-testing.lock/owner.json';owner=json.loads(p.read_text());owner.update(state='DEVELOPMENT',active_camera_test=False);p.write_text(json.dumps(owner,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:r.get(k) for k in ['status','selector','runtime','available_bytes','health','connection']}))
