from pathlib import Path
import json,hashlib,subprocess,tempfile
H=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
r=json.loads((H/'receipt.json').read_text());tests=json.loads((H/'host-results.json').read_text());pref=json.loads((H/'pref-scope-results.json').read_text())
assert tests['passed']==23 and tests['failed']==0
assert pref['passed']==3 and pref['failed']==0
candidate=H/'af_intent_init_retry.sh'; base=Path(r['source'])
assert sha(base)==r['source_sha256']; assert sha(candidate)==r['candidate_sha256']
syntax=subprocess.run(['sh','-n',str(candidate)],capture_output=True,text=True);assert syntax.returncode==0,syntax.stderr
with tempfile.TemporaryDirectory(dir=H/'host') as td:
 out=Path(td)/'patched.sh'
 p=subprocess.run(['patch','--silent','--output',str(out),str(base),str(H/'startup-read-retry.patch')],capture_output=True,text=True)
 assert p.returncode==0,(p.stdout,p.stderr)
 assert sha(out)==sha(candidate)
check=subprocess.run(['git','diff','--no-index','--check',str(base),str(candidate)],capture_output=True,text=True)
assert check.returncode in (0,1) and not(check.stdout+check.stderr),(check.returncode,check.stdout,check.stderr)
r.update(patch_sha256=sha(H/'startup-read-retry.patch'),host_helper_passed=tests['passed'],host_pref_scope_passed=pref['passed'],host_failed=0,host_runner_exitcodes=[0,0],patch_application_exitcode=p.returncode,patch_result_matches_candidate=True,diff_check_exitcode=check.returncode,diff_check_output=check.stdout+check.stderr,enum_whitelist_added=False,owner_failures_diagnosed=True,owner_failure_retry=False,freeze17g_modified=False)
(H/'receipt.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
