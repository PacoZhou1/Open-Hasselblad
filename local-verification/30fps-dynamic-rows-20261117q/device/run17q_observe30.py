"""One frozen30 slotwait diagnostic via gatednative runner; hostADB only during ownerhandoff."""
from pathlib import Path
import sys,json,time,hashlib,subprocess,traceback
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'))
from device_ops import connect,q,state,adb,gui_command,read_small
config=json.loads((O/'frozen-run-plan.json').read_text())
import argparse
parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true');parser.add_argument('--plan-sha256');args=parser.parse_args()
if args.execute:assert hashlib.sha256((O/'frozen-run-plan.json').read_bytes()).hexdigest()==args.plan_sha256,'Frozenrunnerplan mismatch'
CASE=config['CASE'];OLD=config['original_i24'];NEW=config['system_path'];OSHA=config['original_i24_sha'];NSHA=config['candidate_sha'];CAND=Path(config['candidate'])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(CAND)==NSHA and CAND.stat().st_size==config['candidate_bytes']
for n in ['session_q.sh','supervisor_q.sh','stage_q.sh','rollback_q.sh','native_observe17q_runner.sh']:subprocess.run(['sh','-n',str(O/n)],check=True)
# Prove clone scope exactly rather than modifying frozen basefiles.
base=R/'releases/x2v-20261117i-histogram-24-25-candidate/files/system/etc/x2v';s=(base/'x2v_video_session_20261117i.sh').read_text();assert (O/'session_q.sh').read_text()==s.replace('    LIB=/system/lib64/libx2v_vot30_writerfix_20261117g.so\n    LIB_SHA=356e55c96a75223d31bd18210b563dfbebe0162273e8fc10b9062f5e61e1f2e2','    LIB='+NEW+'\n    LIB_SHA='+NSHA)
v=(base/'x2v_video_supervisor_20261117i.sh').read_text();assert (O/'supervisor_q.sh').read_text()==v.replace('SESSION=/system/etc/x2v/x2v_video_session_20261117i.sh','SESSION='+CASE+'/session_q.sh')
assert sha(O/'backups/original17i24.so')==OSHA
r={'status':'PREPARED','candidate_sha':NSHA,'candidate_bytes':config['candidate_bytes'],'one30source_authorized':True,'recording_authorized':True,'host_factory_requests_during_handoff':0,'frozen_shell_hashes':{n:sha(O/n) for n in ['session_q.sh','supervisor_q.sh','stage_q.sh','rollback_q.sh','native_observe17q_runner.sh']}}
def save(): (O/'observe17q30-report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
if '--execute' not in sys.argv:save();print('PREPARED ONLY; no devicecontact');sys.exit(0)
p=R/'local-verification/camera-testing.lock/owner.json';owner=json.loads(p.read_text());assert owner['owner']=='codex-gyro-ibis-20261117';owner.update(state='TESTING',active_camera_test=True);p.write_text(json.dumps(owner,ensure_ascii=False,indent=2)+'\n')
staged=False;gate_open=False;r['status']='RUNNING';save()
try:
 with connect(verify_identity=False) as c:
  r['before']=state(c);assert r['before']['mode']=='photo' and r['before']['photo_ready'] and r['before']['session']=='down' and r['before']['source_pid']==0
  r['before_health']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state');assert 'active_error = false' in r['before_health'] and 'E_TemperatureStatus_Low' in r['before_health']
  r['before_runtime']=q(c,"tr '\\000' ' ' </proc/"+str(r['before']['supervisor_pid'])+'/cmdline');assert 'x2v_video_supervisor_20261117b.sh' in r['before_runtime']
  r['boot_before']=q(c,'ls /system/etc/x2v/x2v_product_boot_*.sh | tail -n 1');assert r['boot_before'].endswith('20261117b.sh')
  r['boot_id']=q(c,'cat /proc/sys/kernel/random/boot_id');assert q(c,'cat /blackbox/x2v-native-20261011/product/raw-histogram.enabled')=='1'
  q(c,'mkdir -p '+CASE);assert q(c,'test ! -e '+CASE+'/done.json;echo $?')=='0','No completedrun overwrite'
  for local,name in [(CAND,'new30.so')]+[(O/n,n) for n in ['session_q.sh','supervisor_q.sh','stage_q.sh','rollback_q.sh','native_observe17q_runner.sh']]:adb('push',local,CASE+'/'+name)
  staged=True;r['stage_reply']=c.factory_shell('sh '+CASE+'/stage_q.sh',capture_ms=8000).strip();assert r['stage_reply'].endswith('STAGED_Q30_ORIGINAL_BACKUP_OK');r['statfs_after_stage']=q(c,'stat -f -c "%a %f %S" /system');r['mount_after_stage']=q(c,"grep ' /system ' /proc/mounts");assert ' ro,' in r['mount_after_stage']
  # Native runner starts with a closed gate while stockowner is still stable.
  pid=q(c,'toybox nohup setsid sh '+CASE+'/native_observe17q_runner.sh >'+CASE+'/runner.log 2>&1 & echo $!');assert pid.isdigit();r['runner_pid']=int(pid);r['pre_gate_factory_complete']=True;save()
 # ReleasefactoryUSB context before openinghandoffgate. No q/state(c) until stable17bconfirmed.
 adb('shell','p=$(pidof adbd);echo '+pid+' >/acct/uid_0/pid_$p/cgroup.procs');adb('shell','touch '+CASE+'/handoff.go');gate_open=True;r['gate_host_epoch']=time.time();r['status']='NATIVE_RUNNER_ACTIVE';save()
 deadline=time.monotonic()+230;r['passive_state_history']=[]
 while True:
  raw=adb('exec-out','cat',CASE+'/done.json')
  try:done=json.loads(raw)
  except Exception:done=None
  if done is not None:r['native_done']=done;break
  # Lowinterferencecontrol: onlydone marker every2seconds; nostatefetch.
  save()
  if time.monotonic()>deadline:raise RuntimeError('Nativeobserver/cleanup bounded230s deadline; no factoryprobe into unstableowner')
  time.sleep(2)
 # ADB copied finalstate and done must prove stableowner before using factoryagain.
 r['final_state_via_ADB']=json.loads(adb('exec-out','cat',CASE+'/final-state.json'));x=r['final_state_via_ADB'];assert done['cleanup_ok']==1 and x['mode']=='photo' and x['photo_ready'] and x['session']=='down' and x['source_pid']==0,'No factoryfollowup withoutstablephoto'
 names=['runner-events.log','runner.log','done.json','final-state.json','final-GUI.json','final-mount.txt','final-boot-id.txt','rollback-result.txt','owned-proc-stat.txt','owned-maps.txt','owned-existing-logcat.txt','init-guard-witness.log','frame-timing.json','frame-evidence.jsonl','priority-evidence.jsonl','evidence-save-log.txt','source-meminfo.txt','source-status.txt','scheduler-after-stop.txt','video.json','clip-path.txt','clip-size.txt','clip-sidecars.txt','record-request-uptime.txt','recording-observed-uptime.txt','stop-request-uptime.txt','pre-record-raw.json','first-record-raw.json','first-record-state.json','record-status.json','post-record-status.json','post-record-raw.json','post-record-state.json']+[f'observed-{kind}-{i}.json' for kind in ['raw','status','state'] for i in [0,1]]+[a+'-'+b for a in ['observed','firstfail'] for b in ['service.log','service.log.1','session.log','session.log.1']]
 r['fetched']={}
 for n in names:
  b=adb('exec-out','cat',CASE+'/'+n)
  if b.startswith(b'cat:') and b'No such file' in b:continue
  (O/('q30-'+n)).write_bytes(b);r['fetched'][n]=len(b)
 with connect(verify_identity=False) as c:
  r['final_state']=state(c);r['final_runtime']=q(c,"tr '\\000' ' ' </proc/"+str(r['final_state']['supervisor_pid'])+'/cmdline');assert '/system/etc/x2v/x2v_video_supervisor_20261117b.sh' in r['final_runtime']
  r['final_original_sha']=q(c,'sha256sum '+OLD);assert r['final_original_sha'].split()[0]==OSHA;r['k_absent']=q(c,'test ! -e '+NEW+';echo $?');assert r['k_absent']=='0'
  r['final_mount']=q(c,"grep ' /system ' /proc/mounts");assert ' ro,' in r['final_mount'];r['boot_after']=q(c,'ls /system/etc/x2v/x2v_product_boot_*.sh | tail -n 1');assert r['boot_after']==r['boot_before']
  r['final_health']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state,screen_idle_timeout')

  # Stockowner is stable again: inspect onlyMOV metadata, never copy fullMOV.
  clip_file=O/'q30-clip-path.txt'
  if clip_file.exists():
   import re,struct
   import extract_sparse_frames as M
   M.HERE=O;M.CASE=CASE
   clip=clip_file.read_text().strip();assert re.fullmatch(r'/mnt/media_rw/ssd/X2V_RAW/[A-Za-z0-9_.-]+\.mov',clip)
   total=int(q(c,'stat -c %s '+clip));head=M.remote_bytes(c,clip,0,64,'q-mov-head');ftyp,at,n=M.movie_layout(head,total);assert 0<n<256*1024
   moov=M.remote_bytes(c,clip,at,n,'q-mov-moov');(O/'q30-mov-head.bin').write_bytes(head);(O/'q30-mov-moov.bin').write_bytes(moov)
   sizes,offsets,delta=M.tables(moov);mdia=M.child(M.child(M.child(moov,b'moov'),b'trak'),b'mdia');mdhd=M.child(mdia,b'mdhd');timescale=struct.unpack_from('>I',mdhd,12 if mdhd[0]==0 else 20)[0]
   r['MOV']={'clip':clip,'bytes':total,'moov_bytes':n,'samples':len(sizes),'timescale':timescale,'sample_delta':delta,'declared_fps':timescale/delta,'PTS_semantics':'constantMOVsampletimeline; separate from physicalRAWsource_us continuity'}
   vv=json.loads((O/'q30-video.json').read_text());r['video_metadata']=vv;r['physical_source_fps']=(vv['frames']-1)*1e6/vv['source_span_raw'] if vv.get('source_span_raw',0)>0 and vv['frames']>1 else None
   findings=[]
   if len(sizes)!=vv['frames']:findings.append('MOVsamplecount does not match nativeframes')
   if any(vv.get(k,0) for k in ['dropped','lost','error','motion_error','raw_gap_before_id','prepare_failure_code']):findings.append('OriginalRAW/prepare/drop/error finding preserved')
   if not any(vv.get(k,0) for k in ['dropped','lost','error']) and (r['physical_source_fps'] is None or r['physical_source_fps']<29.97):findings.append('Gapfree sourcecadence below30fps threshold')
   r['source_density_eligible']=not any(vv.get(k,0) for k in ['dropped','lost','error'])
   r['new_flow_control_counters']={k:value for k,value in vv.items() if any(word in k.lower() for word in ['wait','recovered','timeout'])}
   r['recording_findings']=findings
   r['firstfault_timing']={'classification':'UNRESOLVED exactfirstsecond if faultpresent; no first_source_us exported','absolute_fields':{k:vv[k] for k in vv if k.startswith(('raw_gap','prepare_failure'))},'request_monotonic_uptime':(O/'q30-record-request-uptime.txt').read_text() if (O/'q30-record-request-uptime.txt').exists() else None,'sample_anchors':'pre/first/postrecord raw snapshots retained; no guessed sourceanchor'}
  r['lease']=q(c,'cat /blackbox/x2v-native-20261011/keepawake.lease;date +%s');r['wake_active']=q(c,'cat /sys/power/wake_lock')
 r['host_keepawake_health']=json.loads((R/'local-verification/keepawake-host-health.json').read_text());r['status']='PASS nativeTrace lowinterference20s andfullrollback' if done['result']=='PASS' else 'FAIL init/continuityobservation; fullrollbackPASS';r['cleanup']='PASS i24restored/lremoved/17bphoto/systemro'
 if r.get('recording_findings'):r['status']='FAIL shortrecord findings; fullrollbackPASS'
except Exception as e:
 r.update(status='FAIL',exception=repr(e),traceback=traceback.format_exc());save()
 if staged and not gate_open:
  with connect(verify_identity=False) as c:r['pregate_rollback']=c.factory_shell('sh '+CASE+'/rollback_q.sh',capture_ms=8000).strip()
finally:
 if r.get('cleanup','').startswith('PASS') or (not gate_open):
  owner=json.loads(p.read_text());owner.update(state='DEVELOPMENT',active_camera_test=False);p.write_text(json.dumps(owner,ensure_ascii=False,indent=2)+'\n')
 r['connection']='released';save()
print(json.dumps({k:r.get(k) for k in ['status','native_done','exception','cleanup','host_factory_requests_during_handoff','recording_findings','physical_source_fps','connection']}))
