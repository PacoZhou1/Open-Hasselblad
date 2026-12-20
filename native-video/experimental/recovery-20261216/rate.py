"""Full field of view G50 is an explicit per-boot choice. Do not save it over the regular rate."""
from switch import HERE,one
import sys,re
sys.path.insert(0,str(HERE.parent/'field-20261215'))
from ui50 import TOKEN,ID,transform_clock,transform_main,test_clock
def profiles(s):
    row=next(l for l in s.splitlines() if 'id: "raw_3920_2946_30"' in l)
    new=row.replace('_30"','_50"').replace('fps: 30','fps: 50').replace('实验性 · 可能掉帧','试验 · 无降噪 · 可能掉帧')
    assert ID in new and 'fps: 50' in new
    return one(s,row,row+'\n'+new)
def gui(s):
    s=transform_main(s)
    return one(s,'rec.profileId==="raw_3920_2946_30");','rec.profileId==="raw_3920_2946_30" || rec.profileId==="raw_3920_2946_50");')
def session(s,lib,libsha,conf,confsha):
    offsets=[m.start()for m in re.finditer(r'\n 30\)',s)]
    assert len(offsets)==2
    for k in reversed(offsets):
        end=s.index(';;',k)+2
        entry=s[k:end].replace(' 30)',' 50)').replace('GROUP13_MODE21D30_PRR_AF_V1',TOKEN)
        if 'X2V_OEM_DPC_PROFILE' in entry:
            entry=entry.replace('MODE21_D30_V1','MODE21_G50_V1')
            for key,v in [('LIB',lib),('LIB_SHA',libsha),('CONF',conf),('CONF_SHA',confsha)]:
                entry,n=re.subn('    '+key+'=[^\n]+','    '+key+'='+v,entry)
                assert n==1
        s=s[:end]+entry+s[end:]
    old='        30) ep_tag=GROUP13_MODE21D30_PRR_AF_V1;;'
    return one(s,old,old+'\n        50) ep_tag='+TOKEN+';;')
def supervisor(s):
    # The persisted decoder still deliberately rejects 50. Switching to any
    # normal profile goes through the original, durable path as before.
    return one(s,'choose_profile() {\n    profile_decode "$1" || return 1','''choose_profile() {
    if [ "$1" = raw_3920_2946_50 ]; then
        PROFILE=$1; CODEC=prores_raw; FPS=50
        LAST=""; DETAIL=""; ENTER_FAILS=0; ENTER_AT=0
        log "profile $PROFILE fps=$FPS temporary"
        return 0
    fi
    profile_decode "$1" || return 1''')
