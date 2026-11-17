from pathlib import Path
import sys,json,hashlib,time
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'))
from device_ops import connect,state,q,adb
P=R/'releases/x2v-20261117q-dynamicrows';T=P/'x2v-20261117q-permanent.tar';C='/blackbox/x2v-permanent-20261117q'
assert hashlib.sha256(T.read_bytes()).hexdigest()=='bdf2c6074d91d4f791b8e7f85db0b54e6de41c3ab32ecc8ec676639b5e24fee2'
assert hashlib.sha256((P/'manifest.json').read_bytes()).hexdigest()=='3763741492d16584418e0dff1b059328988a10d1c15f5299f870539d33b4c73c'
p=R/'local-verification/camera-testing.lock/owner.json';owner=json.loads(p.read_text());assert owner['owner']=='codex-gyro-ibis-20261117';owner.update(state='TESTING',active_camera_test=True);p.write_text(json.dumps(owner,ensure_ascii=False,indent=2)+'\n')
r={'time':time.time(),'handoff_factory_requests':0}
try:
 with connect(verify_identity=False) as c:
  r['before']=state(c);s=r['before'];assert s['mode']=='photo' and s['photo_ready'] and s['session']=='down' and s['source_pid']==0
  r['health']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state');assert 'active_error = false' in r['health'] and 'E_TemperatureStatus_Low' in r['health']
  r['lease']=q(c,'cat /blackbox/x2v-native-20261011/keepawake.lease;date +%s')
  q(c,'mkdir -p '+C);adb('push',T,C+'/delivery.tar')
  r['extract']=c.factory_shell('tar -xf '+C+'/delivery.tar -C '+C+';echo EXTRACT_RC:$?',capture_ms=8000).strip();assert 'EXTRACT_RC:0' in r['extract']
  r['stage']=c.factory_shell('sh '+C+'/scripts/stage.sh',capture_ms=25000).strip();assert r['stage'].endswith('STAGED_Q_WITH_17B_BOOT_UNCHANGED'),r['stage']
  r['space']=q(c,'stat -f -c "%a %f %S" /system');r['mount']=q(c,"grep ' /system ' /proc/mounts");assert ' ro,' in r['mount']
  r['selector']=q(c,'ls /system/etc/x2v/x2v_product_boot_*.sh | tail -n 1');assert r['selector'].endswith('20261117b.sh')
  r['dependency_check']=adb('exec-out','cat',C+'/dependencies-check.log').decode();assert r['dependency_check'].count(': OK')==107
  r['status']='STAGED'
except Exception as e:r['status']='FAIL';r['error']=repr(e);raise
finally:(O/'stage-report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:r[k] for k in ['status','space','selector','stage']},ensure_ascii=False))
