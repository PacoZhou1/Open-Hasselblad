from pathlib import Path
import tempfile, subprocess, json, os, hashlib
H=Path(__file__).resolve().parent; R=H.parents[4]
source=R/'releases/x2v-20261116c/files/system/etc/x2v/x2v_vot_preference_20261113b.sh'
results=[]
for original,atomic_rc in [('false',0),('true',0),('true',1)]:
 with tempfile.TemporaryDirectory(dir=H/'host') as td:
  p=Path(td);(p/'ledger').write_text(f'{original} {original} 0\n')
  atomic=p/'atomic';atomic.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$QA_PREF_CALLS"\nexit "$QA_ATOMIC_RC"\n');atomic.chmod(0o755)
  script='''. "$1"
pref_log() { :; }
af_intent_pid=123; p=9879; af_intent_startup_attempt=2
pref_commit_request arm false; rc=$?
[ "$af_intent_pid:$p:$af_intent_startup_attempt" = '123:9879:2' ] || exit 20
printf '%s\\n' "$rc"
'''
  env={**os.environ,'PREF_LEDGER':str(p/'ledger'),'X2V_PREF_ATOMIC':str(atomic),'QA_PREF_CALLS':str(p/'calls'),'QA_ATOMIC_RC':str(atomic_rc)}
  r=subprocess.run(['sh','-c',script,'qa',str(source)],env=env,capture_output=True,text=True)
  expected=atomic_rc if original=='true'else 0
  ok=r.returncode==0 and r.stdout.strip()==str(expected)
  results.append(dict(original=original,atomic_rc=atomic_rc,status='PASS'if ok else'FAIL',exitcode=r.returncode,output=r.stdout,stderr=r.stderr,atomic_calls=(p/'calls').read_text()if(p/'calls').exists()else''))
report=dict(layer='actual installed dependency source, mocked atomic subprocess; shell variable scope only',source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),tests=results,passed=sum(x['status']=='PASS'for x in results),failed=sum(x['status']=='FAIL'for x in results))
(H/'pref-scope-results.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2));raise SystemExit(bool(report['failed']))
