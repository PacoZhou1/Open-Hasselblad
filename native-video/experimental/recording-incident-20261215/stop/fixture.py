"""Extract start and stop writers. The device fixture has no live mailbox or recorder."""
from inline import supervisor,edit
from pathlib import Path
import json,sys,tempfile,os,subprocess,statistics
HERE=Path(__file__).resolve().parent
def function(s,k):
    a=s.index('\n'+k+'() {')+1
    return s[a:s.index('\n}',a)+2]
def definitions():
    s=supervisor();new=edit(s)
    parts=[s[s.index('if [ -n "${KSH_VERSION'):s.index('\nlog() {')]]
    for prefix,raw in [('old',s),('new',new)]:
        for name in ['post_stop','send_record']:
            src=function(raw,name)
            parts.append(src.replace(name+'() {',prefix+'_'+name+'() {'))
    parts.append('''
log() { :; }
rec_ack() { return "${answer:-0}"; }
rx_field() { VALUE=$n; }
''')
    code='\n'.join(parts)
    assert not any(t in code for t in ('/tmp/x2v','/blackbox/','/system/','odindb-send','/mnt/','setprop','kill '))
    assert code.count('mv "$LIVE/command.tmp" "$LIVE/command"')==4
    return code
def fixture():
    header='''#!/system/bin/sh
set -eu
umask 077
LIVE=$(mktemp -d /data/local/tmp/inline-XXXXXX)
[ -d "$LIVE" ] || exit 4
RUN=$LIVE
trap 'rm -f "$LIVE/command" "$LIVE/command.tmp" "$LIVE/seq" "$LIVE/prr.ticket"; rmdir "$LIVE"' EXIT
'''
    return header+definitions()+'''
CMD_ID=1765771200-5;START_SOURCE=1991;START_TICK=8345000
d="/fixture/X2V_PRR_20261215_203009";codec=prores_raw
cs() { read up rest < /proc/uptime; T=${up%.*}${up#*.}; }
for way in old new new old new old old new;do
    START_SEQ=1
    cs;begin=$T
    report_line 1 > "$LIVE/seq"
    "${way}_send_record"
    cs;mid=$T
    IFS= read -r start < "$LIVE/command"
    [ "$start" = "2 rec $d $codec" ] || exit 21
    IFS= read -r ticket < "$RUN/prr.ticket"
    [ "${ticket% *}" = "$CMD_ID $START_SOURCE 2 $d $START_TICK" ] || exit 22
    "${way}_post_stop"
    cs
    IFS= read -r last < "$LIVE/command"
    [ "$last" = "3 stop" ] || exit 23
    IFS= read -r seq < "$LIVE/seq"
    [ "$seq" = 3 ] || exit 24
    report_line "$way $((10*(mid-begin))) $((10*(T-mid)))"
done
report_line done
'''
def result(out):
    rows=out.strip().splitlines()
    assert rows[-1]=='done' and len(rows)==9,rows
    numbers=[(p,int(r),int(s))for p,r,s in (x.split()for x in rows[:-1])]
    avgs={k:[statistics.median(t)for t in zip(*(v[1:]for v in numbers if v[0]==k))] for k in ('old','new')}
    print(avgs)
    (HERE/'inline-device.json').write_text(json.dumps(dict(scope='Isolated serial shell test in scratch directory. Simulated success responses. Centisecond resolution. Not a live recording or GUI test.',keys=['start_ms','stop_ms'],samples=numbers,median=avgs),indent=2)+'\n')
