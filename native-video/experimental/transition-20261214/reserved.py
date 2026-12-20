"""Temporary 30p test: reserve with one program; never change clip publishing."""
from reserve import OUT
from patch import one
import re,json,hashlib
from post import shorten
def apply(payload,runtime,dest,slot):
    src=(OUT/'reserve').read_bytes()
    sha=hashlib.sha256(src).hexdigest()
    assert sha==json.loads((OUT/'receipt.json').read_text())['sha256']
    slotname='/system/bin/x2v_slot_'+sha[:8]
    for k,v in [('D',dest),('src',dest+'/reserve'),('new',slotname),('hex',sha)]:
        slot,n=re.subn('(?m)^'+k+'=.*$',k+'='+v,slot)
        assert n==1
    slot=one(slot,'chmod 644','chmod 755')
    s=shorten(payload['supervisor.sh'].decode())
    s=one(s,'    d=$(x2v_new_prr_dir) || d=""',
        r'''    if [ -d "$CLIPS/.x2v-staging" ] && [ -d "$CLIPS/.x2v-meta" ]; then
        d=$(@SLOT@) || d=""
        case "$d" in "$CLIPS"/.x2v-staging/X2V_PRR_*) ;; *) d="";; esac
        case "${d##*/}" in *[!A-Za-z0-9_]*) d="";; esac
        [ -d "$d" ] && [ ! -L "$d" ] || d=""
    else
        d=$(x2v_new_prr_dir) || d=""
    fi'''.replace('@SLOT@',slotname))
    payload['slot.sh']=slot.encode()
    payload['reserve']=src
    payload['supervisor.sh']=s.encode()
    runtime[slotname]=sha
