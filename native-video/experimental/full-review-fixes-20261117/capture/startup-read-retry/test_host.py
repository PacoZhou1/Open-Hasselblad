from pathlib import Path
import os,json,subprocess,time,tempfile
H=Path(__file__).resolve().parent;OUT=H/'host';OUT.mkdir(exist_ok=True)
STUB='''#!/usr/bin/env python3
import os,json,sys,time
from pathlib import Path
p=Path(os.environ['QA_CASE']);cfg=json.loads((p/'config.json').read_text());args=sys.argv[2:];seconds=int(sys.argv[1]);n=int((p/'count').read_text())
def trace(v):
 with (p/'trace.jsonl').open('a') as f:f.write(json.dumps(v)+'\\n')
if '-p'in args:
 key=args[args.index('-p')+1]
 if '--'in args:trace(dict(kind='set',args=args));sys.exit(0)
 if key.startswith('af_status,'):
  n+=1;(p/'count').write_text(str(n));o=cfg['outcomes'][min(n-1,len(cfg['outcomes'])-1)];trace(dict(kind='query_af',attempt=n,timeout=seconds,outcome=o))
  if cfg.get('owner_change_at')==n:(p/'owner').write_text('999')
  if cfg.get('cancel_at')==n:(p/'cancel').write_text('1')
  if o=='timeout':time.sleep(seconds);sys.exit(124)
  if o=='error':sys.exit(1)
  if o=='missing':print('af_status = E_AutoFocusStatus_Idle(1)');sys.exit(0)
  print('af_status = '+('bad'if o=='invalid_status'else 'E_AutoFocusStatus_Max(4)'if o=='valid_other_status'else 'E_AutoFocusStatus_RunningCont(3)'if o=='busy'else 'E_AutoFocusStatus_Idle(1)'))
  for k in ['find_focus_active','find_focus_extended_active','start_session_active','stop_session_active']:print(k+' = '+(''if o=='missing_bool'and k=='stop_session_active'else 'maybe'if o=='invalid_bool'else 'false'))
  sys.exit(0)
 if key=='touch_tracking,arbitrary_tracking,focus_point':
  trace(dict(kind='query_flags'));print('touch_tracking = false\\narbitrary_tracking = false\\nfocus_point = 0');sys.exit(0)
if '-m'in args:trace(dict(kind='stop',args=args));sys.exit(0)
trace(dict(kind='unexpected',args=args));sys.exit(1)
'''
SHELL=''' . "$1"
LOG="$QA_CASE/native.log"
owned_pid() {
 n=$(cat "$QA_CASE/owner-checks"); n=$((n+1)); echo "$n" > "$QA_CASE/owner-checks"
 if [ "$n" = "${QA_OWNER_FAIL_CHECK_AT:-0}" ]; then printf '%s' "${QA_OWNER_FAIL_VALUE-999}" > "$QA_CASE/owner"; fi
 cat "$QA_CASE/owner"
}
cancel_enter() { [ -f "$QA_CASE/cancel" ]; }
log() { printf '%s\\n' "$*" >> "$QA_CASE/events.log"; }
pref_commit_request() {
 printf '%s\\n' "$*" >> "$QA_CASE/ledger.log"
 [ "${QA_LEDGER_CHANGE_OWNER:-0}" != 1 ] || echo 999 > "$QA_CASE/owner"
 [ "${QA_LEDGER_CANCEL:-0}" != 1 ] || touch "$QA_CASE/cancel"
 return 0
}
af_intent_clock_cs() { af_intent_now_cs=$(python3 -c 'import time; print(int(time.time()*100))'); }
sleep() { printf '%s\\n' "$*" >> "$QA_CASE/sleeps.log"; /bin/sleep "$@"; }
af_intent_clear_at_entry 123
'''
tests=[]
def case(name,cfg,expected,check):
 p=OUT/name;p.mkdir(exist_ok=True);b=p/'bin';b.mkdir(exist_ok=True);stub=b/'timeout';stub.write_text(STUB);stub.chmod(0o755)
 for f in ['trace.jsonl','events.log','ledger.log','sleeps.log','native.log','cancel']:
  if (p/f).exists():(p/f).unlink()
 (p/'owner').write_text('123');(p/'owner-checks').write_text('0');(p/'count').write_text('0');(p/'config.json').write_text(json.dumps(cfg));env={**os.environ,'QA_CASE':str(p),'PATH':str(b)+os.pathsep+os.environ['PATH'],**{k:str(v)for k,v in cfg.get('env',{}).items()}};start=time.monotonic();r=subprocess.run(['sh','-c',SHELL,'qa',str(H/'af_intent_init_retry.sh')],env=env,capture_output=True,text=True);elapsed=time.monotonic()-start
 trace=[json.loads(x)for x in (p/'trace.jsonl').read_text().splitlines()]if(p/'trace.jsonl').exists()else[];events=(p/'events.log').read_text()if(p/'events.log').exists()else''
 ok=(r.returncode==0)==expected
 try:assert ok,(r.returncode,r.stderr,events);check(trace,events,elapsed,p);status='PASS';error=''
 except AssertionError as e:status='FAIL';error=str(e)
 item=dict(name=name,status=status,helper_exitcode=r.returncode,elapsed_seconds=elapsed,queries=sum(t['kind']=='query_af'for t in trace),events=events,error=error);tests.append(item)
def no_mutations(t):assert not any(x['kind']in['stop','set']for x in t),t
def retry_ok(t,e,dt,p):assert [x['outcome']for x in t if x['kind']=='query_af']==['timeout','idle'];assert 'type=timeout rc=124'in e and 'read_ok attempt=2'in e;assert dt<5;no_mutations(t)
case('first_timeout_then_idle',dict(outcomes=['timeout','idle']),True,retry_ok)
def healthy(t,e,dt,p):assert len([x for x in t if x['kind']=='query_af'])==1;assert not(p/'sleeps.log').exists();assert 'read_ok attempt=1'in e;no_mutations(t)
case('healthy_first_read_no_sleep',dict(outcomes=['idle']),True,healthy)
def all_timeouts(t,e,dt,p):assert dt<5.2,(dt,e);assert sum(x['kind']=='query_af'for x in t)<=3;assert 'type=timeout'in e;no_mutations(t)
case('persistent_timeout_bounded_wall',dict(outcomes=['timeout']),False,all_timeouts)
for kind,reason in [('missing','missing_fields'),('invalid_status','invalid_status'),('missing_bool','missing_fields'),('invalid_bool','invalid_bool'),('error','query_error')]:
 def check(t,e,dt,p,reason=reason):assert sum(x['kind']=='query_af'for x in t)==3;assert 'type='+reason in e;assert dt<5;no_mutations(t)
 case('always_'+kind,dict(outcomes=[kind]),False,check)
for flag,reason in [('owner_change_at','owner_changed'),('cancel_at','cancelled')]:
 def check(t,e,dt,p,reason=reason):assert sum(x['kind']=='query_af'for x in t)==1;assert 'type='+reason in e;assert 'af_intent_owner_failed phase=startup_accept_snapshot' in e;no_mutations(t)
 case(flag,dict(outcomes=['idle'],**{flag:1}),False,check)
def busy(t,e,dt,p):assert sum(x['kind']=='stop'for x in t)==1;assert [x['outcome']for x in t if x['kind']=='query_af']==['busy','idle'];assert 'af_intent_already_idle'not in e and 'af_intent_entry_cleared'in e
case('busy_uses_original_stop_and_idle_confirmation',dict(outcomes=['busy','idle']),True,busy)
def busy_stays(t,e,dt,p):assert sum(x['kind']=='stop'for x in t)==1;assert sum(x['kind']=='query_af'for x in t)==11;assert not any(x['kind']=='set'for x in t);assert 'af_intent_stop_unconfirmed'in e
case('busy_never_idle_does_not_clear_flags',dict(outcomes=['busy']),False,busy_stays)
def missing_then_idle(t,e,dt,p):assert sum(x['kind']=='query_af'for x in t)==2;assert 'type=missing_fields'in e;assert 'read_ok attempt=2'in e
case('incomplete_snapshot_then_valid',dict(outcomes=['missing','idle']),True,missing_then_idle)
for name,env,phase,reason,actual in [
 ('owner_pre_ledger',{'QA_OWNER_FAIL_CHECK_AT':1},'pre_ledger','owner_changed','999'),
 ('owner_missing_pre_ledger',{'QA_OWNER_FAIL_CHECK_AT':1,'QA_OWNER_FAIL_VALUE':''},'pre_ledger','owner_changed','none'),
 ('owner_after_ledger',{'QA_LEDGER_CHANGE_OWNER':1},'post_ledger','owner_changed','999'),
 ('cancel_after_ledger',{'QA_LEDGER_CANCEL':1},'post_ledger','cancelled','not_checked'),
 ('owner_startup_before_query',{'QA_OWNER_FAIL_CHECK_AT':3},'startup_before_query','owner_changed','999'),
 ('owner_query_entry',{'QA_OWNER_FAIL_CHECK_AT':4},'query:af_status,','owner_changed','999'),
 ('owner_clear_confirmation',{'QA_OWNER_FAIL_CHECK_AT':7},'clear_confirmation','owner_changed','999')]:
 def check(t,e,dt,p,phase=phase,reason=reason,actual=actual):
  assert 'af_intent_owner_failed phase='+phase in e,e
  assert 'reason='+reason+' expected=123 actual='+actual in e,e
  assert e.count('af_intent_owner_failed')==1,e
  no_mutations(t)
 case(name,dict(outcomes=['idle'],env=env),False,check)
def owner_busy_stop(t,e,dt,p):
 assert 'af_intent_owner_failed phase=before_stop reason=owner_changed expected=123 actual=999'in e
 no_mutations(t)
case('owner_before_stop',dict(outcomes=['busy'],env={'QA_OWNER_FAIL_CHECK_AT':6}),False,owner_busy_stop)
def original_status_pattern(t,e,dt,p):
 assert [x['outcome']for x in t if x['kind']=='query_af']==['valid_other_status','idle']
 assert sum(x['kind']=='stop'for x in t)==1
 assert 'invalid_status'not in e and 'af_intent_entry_cleared'in e
case('other_valid_enum_preserves_original_nonidle_path',dict(outcomes=['valid_other_status','idle']),True,original_status_pattern)
def owner_stop_confirmation(t,e,dt,p):
 assert 'af_intent_owner_failed phase=stop_confirmation reason=owner_changed expected=123 actual=999'in e
 assert sum(x['kind']=='stop'for x in t)==1
 assert not any(x['kind']=='set'for x in t)
case('owner_stop_confirmation',dict(outcomes=['busy'],env={'QA_OWNER_FAIL_CHECK_AT':7}),False,owner_stop_confirmation)
report=dict(layer='real shell helper; native CLI mocked; timeout sleeps real; shared host wall clock emulates procfs uptime because separate host Python processes expose process-relative monotonic in this environment',tests=tests,passed=sum(t['status']=='PASS'for t in tests),failed=sum(t['status']=='FAIL'for t in tests),camera_operations=False,freeze17g_modified=False)
(H/'host-results.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'passed':report['passed'],'failed':report['failed'],'timings':{t['name']:round(t['elapsed_seconds'],3)for t in tests}},indent=2));raise SystemExit(bool(report['failed']))
