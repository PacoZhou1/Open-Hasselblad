"""Host-only: execute real extracted shell functions against a temporary mode file."""
from pathlib import Path
import unittest,tempfile,subprocess
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
BASE=ROOT/'releases/x2v-20261117q-dynamicrows/files/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh'
CAND=HERE/'candidate/supervisor_q.sh'
def fn(src,name):
 s=src.index(name+'() {');return src[s:src.index('\n}\n',s)+3]
class Recovery(unittest.TestCase):
 def run_case(self,body,baseline=False,recording=False,persist_fail=False):
  src=(BASE if baseline else CAND).read_text()
  with tempfile.TemporaryDirectory(prefix='x2v-recovery-host-') as d:
   init='''set -u
PROD=$1; DESIRED=video; printf 'video\\n' >"$PROD/mode"
GEN_V=9; LOSSES=""; TEST_NOW=68; S_SES=up; S_ST=idle
PENDING_EXIT=0; PENDING_STOP=0; SHUTDOWN=0; JOB=""; JOB_KIND=""
ACTIVE_FPS=25; FPS=25; ENTER_AT=0; DETAIL=""; LAST=""
now() { NOW=$TEST_NOW; }
log() { printf '%s\\n' "$*" >>"$PROD/log"; }
wake() { :; }
start_job() { JOB_KIND=$1; JOB=123; printf '%s %s\\n' "$1" "$DESIRED" >>"$PROD/jobs"; }
finish_exit() { JOB="";JOB_KIND="";S_SES=down; }
'''
   if recording:init+='S_ST=recording\n'
   if persist_fail:init+='mv() { return 1; }\n'
   script=init+'\n'.join(fn(src,n) for n in ['set_desired','session_lost','converge'])+'\n'+body
   p=subprocess.run(['sh','-c',script,'host-fixture',d],capture_output=True,text=True,timeout=4)
   self.assertEqual(p.returncode,0,p.stdout+p.stderr)
 def test_observed_counterexample_original_reenters(self):
  self.run_case('session_lost "service_died pid=2566"; [ "$DESIRED" = video ] || exit 10; finish_exit;converge;[ "$JOB_KIND" = enter ] || exit 11',baseline=True)
 def test_first_hard_death_persists_photo_before_exit(self):
  self.run_case('session_lost "service_died pid=2566";[ "$DESIRED" = photo ] && [ "$(cat "$PROD/mode")" = photo ] && [ "$JOB_KIND" = exit ] || exit 10; grep -qx "exit photo" "$PROD/jobs" || exit 11;finish_exit;converge;[ -z "$JOB" ] || exit 12; [ "$(cat "$PROD/mode")" = photo ] || exit 13')
 def test_hard_death_while_recording_never_attempts_dead_source_stop(self):
  self.run_case('session_lost "service_died pid=2566";[ "$DESIRED" = photo ] && [ "$JOB_KIND" = exit ] && [ "$PENDING_EXIT" = 0 ] || exit 10;finish_exit;converge;[ -z "$JOB" ] || exit 11',recording=True)
 def test_prior_losses_do_not_make_hard_death_retry(self):
  self.run_case('LOSSES="10 20";session_lost "service_died pid=2566";finish_exit;converge;[ "$DESIRED" = photo ] && [ -z "$JOB" ] || exit 10')
 def test_persist_error_still_blocks_this_process_reentry_and_is_logged(self):
  self.run_case('session_lost "service_died pid=2566";finish_exit;converge;[ "$DESIRED" = photo ] && [ -z "$JOB" ] || exit 10;grep -q recovery_photo_persist_failed "$PROD/log" || exit 11;[ "$(cat "$PROD/mode")" = video ] || exit 12',persist_fail=True)
 def test_first_soft_stall_retains_existing_retry(self):
  self.run_case('session_lost "preview_stall gen=9";[ "$DESIRED" = video ] && [ "$JOB_KIND" = exit ] || exit 10;finish_exit;converge;[ "$JOB_KIND" = enter ] || exit 11')
 def test_second_soft_stall_within_five_minutes_stays_photo(self):
  self.run_case('session_lost "preview_stall gen=9";JOB="";JOB_KIND="";TEST_NOW=100;S_SES=up;session_lost "preview_stall gen=10";finish_exit;converge;[ "$DESIRED" = photo ] && [ -z "$JOB" ] || exit 10')
 def test_old_soft_loss_outside_window_allows_existing_retry(self):
  self.run_case('LOSSES="1";TEST_NOW=400;session_lost "preview_stall gen=9";finish_exit;converge;[ "$DESIRED" = video ] && [ "$JOB_KIND" = enter ] || exit 10')
 def test_soft_stall_while_recording_keeps_stop_exit_order(self):
  self.run_case('session_lost "preview_stall gen=9";[ "$JOB_KIND" = stop ] && [ "$PENDING_EXIT" = 1 ] || exit 10;JOB="";JOB_KIND="";S_ST=idle;converge;[ "$JOB_KIND" = exit ] || exit 11',recording=True)
 def test_normal_video_and_photo_converge_unchanged(self):
  self.run_case('converge;[ -z "$JOB" ] || exit 10;set_desired photo;converge;[ "$JOB_KIND" = exit ] || exit 11;finish_exit;converge;[ -z "$JOB" ] || exit 12')
 def test_explicit_user_video_on_after_hard_death_may_enter(self):
  self.run_case('session_lost "service_died pid=2566";finish_exit;converge;set_desired video;converge;[ "$JOB_KIND" = enter ] || exit 10')
if __name__=='__main__':unittest.main(verbosity=2)
