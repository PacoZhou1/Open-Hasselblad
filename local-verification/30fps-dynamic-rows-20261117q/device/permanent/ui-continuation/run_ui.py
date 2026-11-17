from pathlib import Path
import sys,json,time,traceback,urllib.request
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state,adb
C='/blackbox/x2v-q-install-ui-20261117';r={'status':'STARTING','REC_requests':0,'handoff_factory_requests':0,'player_samples':[]};port=None
save=lambda:(O/'ui-report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
try:
 with connect(verify_identity=False) as c:
  r['before']=state(c);assert r['before']['photo_ready'] and r['before']['source_pid']==0
  q(c,'mkdir -p '+C);assert q(c,'test ! -e '+C+'/done.json;echo $?')=='0'
  adb('push',O/'native_ui_runner.sh',C+'/runner.sh');pid=q(c,'toybox nohup setsid sh '+C+'/runner.sh >'+C+'/runner.log 2>&1 & echo $!');assert pid.isdigit()
 port=adb('forward','tcp:0','tcp:18763').decode().strip();r['observer_port']=port
 adb('shell','p=$(pidof adbd);echo '+pid+' >/acct/uid_0/pid_$p/cgroup.procs');adb('shell','touch '+C+'/handoff.go');r['status']='GATE_OPEN';save()
 deadline=time.monotonic()+170;progress_done=False
 while True:
  b=adb('exec-out','cat',C+'/done.json')
  try:r['done']=json.loads(b);break
  except Exception:pass
  if not progress_done:
   ready=adb('exec-out','cat',C+'/playing-ready.json')
   try:json.loads(ready);playing=True
   except Exception:playing=False
   if playing:
    until=time.monotonic()+7
    while time.monotonic()<until:
     try:
      with urllib.request.urlopen('http://127.0.0.1:'+port+'/state',timeout=2) as f:v=json.load(f)
      r['player_samples'].append(v);save()
      ps=r['player_samples'];valid=[x for x in ps if x.get('phase')=='playing']
      if len(valid)>1 and valid[-1].get('position',0)>valid[0].get('position',0)+.15:
       r['player_progress_PASS']=True;adb('shell','touch '+C+'/progress.done');progress_done=True;break
     except Exception as e:r.setdefault('player_read_errors',[]).append(repr(e))
     time.sleep(.15)
    if not progress_done:r['player_progress_PASS']=False;progress_done=True
  assert time.monotonic()<deadline,'Native UI bounded deadline; no factory access into handoff'
  time.sleep(1)
 r['final_state']=json.loads(adb('exec-out','cat',C+'/final-state.json'));assert r['done']['cleanup_ok']==1
 names=['runner.log','runner-events.log','done.json','final-state.json','final-GUI.json','final-mount.txt','owned-maps.txt','open-route.txt','playing.bmp','photo-menu.bmp','key-play.txt','key-enter-open.txt','key-enter-pause.txt','key-menu.txt','key-escape.txt','playing-ready.json']+[x+'-GUI.json' for x in ['q-photo','gallery','enter-open','playing','pause-observed','playback-return','photo-before-menu','photo-menu','photo-menu-return']]
 for n in names:
  b=adb('exec-out','cat',C+'/'+n)
  if not b.startswith(b'cat:'):(O/n).write_bytes(b)
 r['status']=r['done']['result'];save()
except Exception as e:r.update(status='FAIL_TOOL',error=repr(e),traceback=traceback.format_exc());save();raise
finally:
 if port:adb('forward','--remove','tcp:'+port)
 save()
print(json.dumps({k:r.get(k) for k in ['status','done','player_progress_PASS','error','final_state']}))
