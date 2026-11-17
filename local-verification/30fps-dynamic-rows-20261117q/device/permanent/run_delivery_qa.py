from pathlib import Path
import sys,json,time,traceback
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,adb,state
C='/blackbox/x2v-q-install-verification-20261117';r={'handoff_factory_requests':0,'status':'STARTING'}
def save():(O/'qa-report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
try:
 with connect(verify_identity=False) as c:
  r['before']=state(c);assert r['before']['photo_ready'] and r['before']['source_pid']==0
  marker=q(c,'cat /blackbox/x2v-permanent-20261117q/staged');assert marker.startswith('STAGED 045d365')
  q(c,'mkdir -p '+C);assert q(c,'test ! -e '+C+'/done.json;echo $?')=='0'
  adb('push',O/'native_delivery_qa.sh',C+'/runner.sh')
  pid=q(c,'toybox nohup setsid sh '+C+'/runner.sh >'+C+'/runner.log 2>&1 & echo $!');assert pid.isdigit();r['runner_pid']=pid
 adb('shell','p=$(pidof adbd);echo '+pid+' >/acct/uid_0/pid_$p/cgroup.procs');adb('shell','touch '+C+'/handoff.go');r['status']='GATE_OPEN';r['gate_epoch']=time.time();save()
 deadline=time.monotonic()+300
 while True:
  b=adb('exec-out','cat',C+'/done.json')
  try:r['done']=json.loads(b);break
  except Exception:pass
  if time.monotonic()>deadline:raise RuntimeError('Bounded native QA deadline; no factory access until stable final proof')
  time.sleep(2)
 r['final_state']=json.loads(adb('exec-out','cat',C+'/final-state.json'));assert r['done']['cleanup_ok']==1
 # Runner has made its own evidence readable only after source handoff completes.
 listing=adb('exec-out','ls',C).decode().splitlines();r['files']=[]
 for n in listing:
  if not n.endswith(('.json','.txt','.log','.bmp')):continue
  (O/n).write_bytes(adb('exec-out','cat',C+'/'+n));r['files'].append(n)
 r['status']=r['done']['result']
except Exception as e:r.update(status='FAIL_TOOL_OR_RUNNER',error=repr(e),traceback=traceback.format_exc());raise
finally:save()
print(json.dumps({k:r.get(k) for k in ['status','done','error','final_state']}))
