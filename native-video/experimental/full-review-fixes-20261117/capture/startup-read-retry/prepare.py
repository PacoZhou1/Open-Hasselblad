from pathlib import Path
import difflib,hashlib,json,subprocess
H=Path(__file__).resolve().parent;R=H.parents[4];B=R/'releases/x2v-20261117g-full-review-candidate/files/system/etc/x2v/x2v_af_intent_init_20261117f.sh'
def once(s,a,b):assert s.count(a)==1,(a,s.count(a));return s.replace(a,b,1)
s=B.read_text();assert hashlib.sha256(B.read_bytes()).hexdigest()=='2729ee4d61410c95958ccf017d3cf9babfae6bf3dd8787c667c9a8e3e18e98bd'
s=once(s,'    if command -v cancel_enter >/dev/null 2>&1 && cancel_enter; then return 1; fi\n    [ "$(owned_pid)" = "$af_intent_pid" ]','''    af_intent_owner_reason=
    if command -v cancel_enter >/dev/null 2>&1 && cancel_enter; then
        af_intent_owner_reason=cancelled
        log "af_intent_owner_failed phase=${1:-unspecified} reason=cancelled expected=$af_intent_pid actual=not_checked"
        return 1
    fi
    af_intent_actual_pid=$(owned_pid)
    if [ "$af_intent_actual_pid" != "$af_intent_pid" ]; then
        af_intent_owner_reason=owner_changed
        log "af_intent_owner_failed phase=${1:-unspecified} reason=owner_changed expected=$af_intent_pid actual=${af_intent_actual_pid:-none}"
        return 1
    fi
    return 0''')
s=once(s,'''    af_intent_owner || return 1
    af_intent_values=$(timeout 2 odindb-send -s camera -p "$1" 2>/dev/null) || return 1
}''','''    af_intent_read_failure=; af_intent_query_rc=0; af_intent_values=
    af_intent_owner "query:$1" || { af_intent_read_failure=$af_intent_owner_reason; return 1; }
    af_intent_values=$(timeout "${2:-2}" odindb-send -s camera -p "$1" 2>/dev/null) || af_intent_query_rc=$?
    if [ "$af_intent_query_rc" != 0 ]; then
        case "$af_intent_query_rc" in 124) af_intent_read_failure=timeout;; *) af_intent_read_failure=query_error;; esac
        return 1
    fi
}''')
s=once(s,'    af_intent_query af_status,find_focus_active,find_focus_extended_active,start_session_active,stop_session_active || return 1','    af_intent_query af_status,find_focus_active,find_focus_extended_active,start_session_active,stop_session_active "${1:-2}" || return 1')
s=once(s,'    case "$af_intent_status" in E_AutoFocusStatus_*\\(*\\)) ;; *) return 1;; esac','''    if [ -z "$af_intent_status" ] || [ -z "$af_intent_ff" ] || [ -z "$af_intent_fe" ] || [ -z "$af_intent_start" ] || [ -z "$af_intent_stop" ]; then
        af_intent_read_failure=missing_fields; return 1
    fi
    case "$af_intent_status" in E_AutoFocusStatus_*\\(*\\)) ;; *) af_intent_read_failure=invalid_status; return 1;; esac''')
s=once(s,'case "$af_intent_bool" in true|false) ;; *) return 1;; esac','case "$af_intent_bool" in true|false) ;; *) af_intent_read_failure=invalid_bool; return 1;; esac')
marker='af_intent_is_idle() {'
wrapper='''# CLOCK_BOOTTIME centiseconds from procfs; no wall-clock/date dependence.
af_intent_clock_cs() {
    read af_intent_up af_intent_unused < /proc/uptime || return 1
    af_intent_now_cs=${af_intent_up%.*}${af_intent_up#*.}
    case "$af_intent_now_cs" in ''|*[!0-9]*) return 1;; esac
}
# Only this initial read is retried. No stop/set command is issued before a
# complete, valid AF snapshot; unknown never counts as idle. Query time plus
# bounded retry delay fits one five-second startup budget (max three reads).
af_intent_query_af_startup() {
    af_intent_startup_attempt=0
    af_intent_clock_cs || { log af_intent_startup_clock_failed; return 1; }
    af_intent_startup_deadline=$((af_intent_now_cs + 500))
    while [ "$af_intent_startup_attempt" -lt 3 ]; do
        af_intent_owner startup_before_query || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=$af_intent_owner_reason rc=owner"; return 1; }
        af_intent_clock_cs || return 1
        af_intent_remaining=$((af_intent_startup_deadline - af_intent_now_cs))
        # Integer timeout rounds down, so a final query cannot overrun the
        # shared deadline. A remaining fraction under one second is not used.
        [ "$af_intent_remaining" -ge 100 ] || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=budget_exhausted rc=budget"; return 1; }
        af_intent_query_seconds=$((af_intent_remaining / 100))
        [ "$af_intent_query_seconds" -le 2 ] || af_intent_query_seconds=2
        af_intent_startup_attempt=$((af_intent_startup_attempt + 1))
        if af_intent_query_af "$af_intent_query_seconds"; then
            af_intent_owner startup_accept_snapshot || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=$af_intent_owner_reason rc=owner"; return 1; }
            af_intent_clock_cs || return 1
            [ "$af_intent_now_cs" -lt "$af_intent_startup_deadline" ] || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=budget_exhausted rc=budget"; return 1; }
            log "af_intent_startup_read_ok attempt=$af_intent_startup_attempt"
            return 0
        fi
        log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=$af_intent_read_failure rc=$af_intent_query_rc raw=$(printf '%.512s' "$af_intent_values" | tr '\\n' ';')"
        case "$af_intent_read_failure" in cancelled|owner_changed) return 1;; esac
        af_intent_clock_cs || return 1
        [ "$af_intent_startup_attempt" -lt 3 ] && [ $((af_intent_startup_deadline - af_intent_now_cs)) -ge 110 ] || return 1
        sleep .1
    done
    return 1
}
'''
s=once(s,marker,wrapper+marker)
s=once(s,'    af_intent_query_af || { log af_intent_af_read_failed; return 1; }','    af_intent_query_af_startup || { log af_intent_af_read_failed; return 1; }')
# Preserve each original owner rejection; only annotate the phase at its callsite.
s=once(s,'''af_intent_set() {
    af_intent_owner || return 1''','''af_intent_set() {
    af_intent_owner "set:$1" || return 1''')
s=once(s,'''    case "$af_intent_pid" in ''|*[!0-9]*) return 1;; esac
    af_intent_owner || return 1''','''    case "$af_intent_pid" in ''|*[!0-9]*) log "af_intent_invalid_owner phase=entry"; return 1;; esac
    af_intent_owner pre_ledger || return 1''')
s=once(s,'''    pref_commit_request arm false || { log af_intent_ledger_failed; return 1; }
    af_intent_owner || return 1''','''    pref_commit_request arm false || { log af_intent_ledger_failed; return 1; }
    af_intent_owner post_ledger || return 1''')
s=once(s,'''    else
        af_intent_owner || return 1''','''    else
        af_intent_owner before_stop || return 1''')
s=once(s,'''        while [ "$af_intent_n" -lt 10 ]; do
            af_intent_owner || return 1''','''        while [ "$af_intent_n" -lt 10 ]; do
            af_intent_owner stop_confirmation || return 1''')
s=once(s,'''    while [ "$af_intent_n" -lt 10 ]; do
        af_intent_owner || return 1''','''    while [ "$af_intent_n" -lt 10 ]; do
        af_intent_owner clear_confirmation || return 1''')
assert 'af_intent_owner ||' not in s
out=H/'af_intent_init_retry.sh';out.write_text(s);p=subprocess.run(['sh','-n',str(out)],capture_output=True,text=True);assert p.returncode==0,p.stderr
(H/'startup-read-retry.patch').write_text(''.join(difflib.unified_diff(B.read_text().splitlines(True),s.splitlines(True),fromfile='x2v_af_intent_init_20261117f.sh',tofile='af_intent_init_retry.sh')))
(H/'receipt.json').write_text(json.dumps(dict(source=str(B),source_sha256=hashlib.sha256(B.read_bytes()).hexdigest(),candidate=str(out),candidate_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),installed=False,camera_operations=False,max_attempts=3,wall_budget_centiseconds=500,per_query_timeout_seconds_max=2,stop_set_before_valid_AF_read=False,shell_syntax_exitcode=p.returncode),indent=2)+'\n');print('prepared',out)
