"""Independent S8 trial. Build from the sealed 14j files, never select a boot image."""
from pathlib import Path
import hashlib,json,subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
WORK=ROOT/'local-verification/remaining-20261214'
BASE=WORK/'20261214j'
OUT=WORK/'latency'
def between(t,first,last):
    i=t.index(first)
    return t[i:t.index(last,i+len(first))]
def once(t,needle,replacement):
    if t.count(needle)!=1:raise ValueError(needle)
    return t.replace(needle,replacement)
def sources():
    manifest=json.loads((BASE/'manifest.json').read_text())
    assert manifest['boot_entry']==False
    def src(name):
        b=(BASE/(name+'.sh')).read_bytes()
        assert hashlib.sha256(b).hexdigest()==manifest['files']['/blackbox/x2v-shutter-20261214j/'+name+'.sh']
        return b.decode()
    return src('supervisor'),src('session')
def build(parallel=False):
    sup,s=sources()
    for k in ('drive_number()','drive_policy()','drive_flags_valid()'):
        assert between(s,k,'\n}')==between(sup,k,'\n}')
    # Functions already checked in the 14i session. Empty-file fallback and
    # idempotent storage publication continue to belong to the old session.
    worker=between(s,'rec_route() {','\nrec() {')+'\n'+(HERE/'job.inc').read_text()
    worker=once(worker,'    drive_policy || return 1','    drive_policy || return 1\n    log record_policy_pass')
    # Reject a command writer switch just before the atomic post.
    worker=once(worker,'    s=$((s+1))','    [ "$s" = "$START_SEQ" ] || return 1\n    s=$((s+1))')
    if parallel:
        worker=once(worker,'    drive_policy || return 1\n    log record_policy_pass\n','')
        old=between(worker,'    valid_pid "$START_SOURCE" && prr_live && rec_route','    codec=prores_raw\n')
        worker=once(worker,old,(HERE/'parallel_prepare.inc').read_text())
    sup=once(sup,'start_job() {',worker+'\nstart_job() {')
    origin=next(v for v in sup.splitlines() if 'sh "$SESSION" "$1"' in v)
    dispatch='''    case "$1:$CODEC" in
        rec:prores_raw|stop:prores_raw)
            prr_short_job "$1" "$CODEC" > "$PROD/job-$1.out" 2>&1 &
            JOB=$!;;
        *)
    '''+origin+'''
            JOB=$!;;
    esac'''
    sup=once(sup,origin+'\n    JOB=$!',dispatch)
    # Avoid a late, unrelated clip's count in the one transition where
    # job_done reaps an acknowledged process sooner than the next loop.
    sup=once(sup,'publish() {\n    s=$S_SES;', '''publish() {
    if [ "$FIRST_FRAME_LOGGED" = 0 ] && [ "$S_SES" = up ] &&
       [ "$DESIRED" = video ] && [ "$CODEC" = prores_raw ] &&
       [ "$JOB_KIND" = rec ] && [ "$RESUME_BLOCK_REC" = 0 ]; then
        if IFS= read -r fresh_line < "$LIVE/status.json"; then
            case "$fresh_line" in
                *'"state":"recording"'*) STL=$fresh_line; sf state; S_ST=$SF;;
            esac
        fi
    fi
    s=$S_SES;''')
    return sup

if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    f=OUT/'supervisor.sh';f.write_text(build())
    subprocess.run(['sh','-n',f],check=True)
    print('Isolated host-only experiment, source size',f.stat().st_size)
