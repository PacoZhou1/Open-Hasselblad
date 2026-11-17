from pathlib import Path
import sys,json,time,traceback
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state,adb
C='/blackbox/x2v-q-postreboot-20261118';r={'REC_requests_authorized':1,'factory_handoff_requests':0,'reboot_requests':0,'status':'STARTING'}
def save():(O/'report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
try:
 with connect(verify_identity=False) as c:
  r['before']=state(c);s=r['before'];assert s['photo_ready'] and s['source_pid']==0 and s['session']=='down' and s['profile_id']=='raw_3920_2946_25'
  r['health_before']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state');assert 'active_error = false' in r['health_before'] and 'E_TemperatureStatus_Low' in r['health_before']
  r['boot_id']=q(c,'cat /proc/sys/kernel/random/boot_id');assert r['boot_id']==json.loads((O.parent/'post-reboot.json').read_text())['boot_id']
  q(c,'mkdir -p '+C);assert q(c,'test ! -e '+C+'/done.json;echo $?')=='0';adb('push',O/'runner.sh',C+'/runner.sh')
  pid=q(c,'toybox nohup setsid sh '+C+'/runner.sh >'+C+'/runner.log 2>&1 & echo $!');assert pid.isdigit();r['runner_pid']=pid
 adb('shell','p=$(pidof adbd);echo '+pid+' >/acct/uid_0/pid_$p/cgroup.procs');adb('shell','touch '+C+'/handoff.go');r['status']='GATE_OPEN';save()
 deadline=time.monotonic()+150
 while True:
  b=adb('exec-out','cat',C+'/done.json')
  try:r['done']=json.loads(b);break
  except Exception:pass
  assert time.monotonic()<deadline,'Native record/restore bound; no factory into unstableowner';time.sleep(2)
 r['final_state']=json.loads(adb('exec-out','cat',C+'/final-state.json'));assert r['done']['cleanup_ok']==1 and r['final_state']['photo_ready'] and r['final_state']['source_pid']==0
 names=['runner-events.log','runner.log','done.json','final-state.json','final-GUI.json','init-guard-witness.log','frame-evidence.jsonl','priority-evidence.jsonl','evidence-save-log.txt']+[f'rate30-{n}' for n in ['video.json','frame-timing.json','maps.txt','before-state.json','before-raw.json','before-GUI.json','after-state.json','after-raw.json','after-GUI.json','status.json','clip-path.txt','service.log','session.log']]+['final-'+n for n in ['service.log','session.log']]
 for n in names:
  b=adb('exec-out','cat',C+'/'+n)
  if not b.startswith(b'cat:'):(O/n).write_bytes(b)
 r['status']=r['done']['result']
except Exception as e:r.update(status='FAIL',error=repr(e),traceback=traceback.format_exc());raise
finally:r['connection']='released';save()
print(json.dumps({k:r.get(k) for k in ['status','done','error','final_state']}))
