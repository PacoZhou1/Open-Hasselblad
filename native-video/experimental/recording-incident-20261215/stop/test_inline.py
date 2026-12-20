"""Rehearse the actual shell fragments for non-approval and error cases.
No device interaction. Compare resulting bytes, request count and return codes.
"""
import tempfile,subprocess,json,os
from pathlib import Path
from fixture import definitions,HERE
def attempt(way,scenario):
    numbers,cmd,take,code,break_at,reply=scenario
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/'command').write_bytes(b'1 prep\n')
        (d/'seq').write_text(numbers+'\n')
        (d/'uptime').write_text('335.42 806.13\n')
        run=definitions().replace('/proc/uptime','uptime')
        run+="""
RUN=.;LIVE=.;CMD_ID='X2V-id-78'; START_SOURCE=17;START_TICK=314931
mv() {
    if [ "$fail" = rename ];then return 1;fi
    command mv "$@"
}
if [ "$fail" = staging ];then mkdir command.tmp;fi
if [ "$fail" = ticket ];then mkdir prr.ticket;fi
if [ "$fail" = seq ];then rm seq;fi
if [ "$fail" = wrong ];then START_SEQ="1";fi
"""+way+"_"+cmd+"\n"
        proc=subprocess.run(['sh'],cwd=td,input=run,text=True,capture_output=True,timeout=2,
            env={'PATH':'/usr/bin:/bin','fail':break_at,'answer':str(reply),'START_SEQ':numbers,'d':take,'codec':code})
        return (proc.returncode,)+tuple((d/k).read_bytes() if (d/k).is_file() else None
                 for k in ['command','seq','prr.ticket','command.tmp'])
def run():
    total=0;ok=0;errors=0
    for seq in ['1','2','99','100','12345','bad','-1','']:
        for cmd in ('send_record','post_stop'):
            for fail in ('','seq','staging','rename','ticket','wrong','reject'):
                r=(seq,cmd,'/fixture/X2V_PRR_20261215_113600_2','prores_raw',fail,2 if fail=='reject' else 0)
                a=attempt('old',r);b=attempt('new',r)
                assert a==b,(r,a,b)
                total+=1
                if a[0]:errors+=1
                else:ok+=1
                if fail in ('rename','staging') or not seq.isdecimal():
                    assert a[0]!=0 and a[1]==b'1 prep\n',(r,a)
                if fail=='reject' and cmd=='send_record':assert a[0]!=0,(r,a)
    result=dict(pairs=total,acknowledged=ok,errors=errors,scope='old vs inline bytes and return code, shell fragment only; synthetic status')
    (HERE/'inline-cases.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
if __name__=='__main__':run()
