"""Optional A9/B1 source transforms. No execution or media mutation here."""
from pathlib import Path
from hashlib import sha256
HERE=Path(__file__).resolve().parent

def one(s,a,b):
    if s.count(a)!=1:raise ValueError('unexpected catalog context: '+a)
    return s.replace(a,b)

def index(s):
    original=HERE.parents[2]/'transition-20261214/catalog/flat.awk'
    if sha256(s.encode()).digest()!=sha256(original.read_bytes()).digest():
        raise ValueError('unreviewed flat.awk')
    return (HERE/'mixed.awk').read_text()

def supervisor(s):
    first=s.index('# Private dry output until the scan')
    last=s.index('# Only the cold-start preference',first)
    assert 'catalog_legacy() {' in s[first:last]
    s=s[:first]+(HERE/'mixed.inc').read_text()+'\n'+s[last:]
    s=one(s,'CAT_RETRY_AT=0; CAT_EMPTY_TRIES=0; CAT_VERIFY_AT=0',
          '''CAT_RETRY_AT=0; CAT_EMPTY_TRIES=0; CAT_VERIFY_AT=0
CAT_STAGE="$REC/catalog.pending.$$"; CAT_RECEIPT="$RUN/catalog.mount.$$"; CAT_EMPTY_MOUNT=""''')
    # The existing catalog_add runs in this same supervisor. It leaves
    # CAT_AGAIN + SAVE_WAIT set if a scan may have missed the just-saved ID.
    # Do not allow that older child to publish over a newer catalog_add.
    return one(s,'    cs; log "catalog_done ms=$(( (CS - CAT_CS) * 10 )) rc=$BG_RC"',
          '''    if [ "$BG_RC" = 0 ];then
        if [ "$CAT_AGAIN" = 1 ] && [ "$SAVE_WAIT" = 1 ];then
            log "catalog_mixed stale"
        elif [ "$S_ST" = recording ] || [ -n "$JOB" ];then
            BG_RC=75
        elif mixed_commit_ok && mv -f "$CAT_STAGE" "$REC/catalog.json";then
            log "catalog_mixed ok"
        else BG_RC=75; CAT_EMPTY_TRIES=0;fi
    elif [ "$BG_RC" = 76 ];then
        IFS= read -r CAT_EMPTY_MOUNT < "$CAT_RECEIPT" || BG_RC=75
    else CAT_EMPTY_TRIES=0; CAT_EMPTY_MOUNT="";fi
    cs; log "catalog_done ms=$(( (CS - CAT_CS) * 10 )) rc=$BG_RC"''')
