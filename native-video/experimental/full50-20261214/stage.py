"""Package a single supervised, time-bounded X2V RAW throughput trial. Offline."""
from build import HERE, ROOT, OUT, one, sha
from pathlib import Path
import re,json,shutil,subprocess,argparse,tarfile
BASE=ROOT/'local-verification/oem-dark-13b-20261213'
LIB='/system/lib64/libx2v_g50_probe1214.so'
def stage(tag,seconds):
    assert re.fullmatch('[a-z][a-z0-9]*',tag) and 1<=seconds<=600
    out=OUT/tag
    assert not (out/'camera-started').exists()
    remote='/blackbox/x2v-check-1214/'+tag
    j=json.loads((out/'receipt.json').read_text())
    assert sha(out/'g50.so')==j['sha256'] and j['conf']==sha(out/'view.conf')
    stage=out/'stage'
    stage.mkdir(exist_ok=True)
    sup=one((BASE/'supervisor.sh').read_text(),'SESSION=/blackbox/x2v-shutter-20261213a/session.sh','SESSION='+remote+'/trial-session.sh')
    sup=one(sup,'raw_3920_2946_30) CODEC=prores_raw; FPS=30;;','raw_3920_2946_30) CODEC=prores_raw; FPS=50;;')
    sess=(BASE/'session.sh').read_text()
    assert sess.count('\n 30)')==2
    sess=sess.replace('\n 30)','\n 50)')
    for a,b in [('/system/lib64/libx2v_quality30_20261212b.so',LIB),
        ('bf2c0c36bcd64524e41cbcebd08230a99dc41773b44803a95a12e9c538aa21ab',j['sha256']),
        ('MODE21_D30_V1','MODE21_G50_V1'),
        ('/blackbox/x2v-vot-rates-20261113g/30/imx861bqr_hb722.conf',remote+'/view.conf'),
        ('b6ccda058a0d8f31dfde9db3d6ae2c6610f766d17f677ace1f9c74b7cbfb5992',j['conf'])]:
        sess=one(sess,a,b)
    old='/blackbox/x2v-13b-dark-1213b'
    slot=(BASE/'v2/slot.sh').read_text().replace(old,remote)
    slot=re.sub('(?m)^src=.*$', 'src='+remote+'/g50.so',slot)
    slot=re.sub('(?m)^new=.*$', 'new='+LIB,slot)
    slot=re.sub('(?m)^hex=.*$', 'hex='+j['sha256'],slot)
    r=(BASE/'v2/run.sh').read_text().replace(old,remote).replace('/system/lib64/libx2v_dpc30_test_13b.so',LIB)
    r=r[:r.index('for j in $(seq 1 120)')]+r[r.index('[ -f go ] && [ ! -e events ]'):]
    r=one(r,'[ -f go ] && ','')
    r=r.replace('tv_selected -- 60','tv_selected -- 76').replace('tv_selected = 60','tv_selected = 76')
    r=one(r,'[ "$(get fps meta.json)" = 30 ]','[ "$(get fps meta.json)" = 50 ]')
    r=one(r,'stat=/tmp/x2v-live/status.json','''stat=/tmp/x2v-live/status.json
[ "$(cat /tmp/x2v-live/fps)" = 50 ]
grep -Fq "driver=20 " "$V/service.log"
grep -Fq "applied=50/1" "$V/service.log"
cp "$stat" pre.json
cat /proc/meminfo > pre.mem
log "source and preview"
''')
    r=one(r,'sleep 2.5','''snap(){
  for t in /proc/"$source"/task/*;do
    read name < "$t/comm" 2>/dev/null || continue
    case "$name" in x2v-enc|x2v-pool|bs_liveview_raw|x2v-harvest|x2v-write)
      read elapsed waitq count < "$t/schedstat" || continue
      read stamp rest </proc/uptime
      echo "$stamp ${t##*/} $name $elapsed $waitq $count"
    esac
  done >"$1.sched"
  cat /sys/devices/system/cpu/cpu0/cpufreq/stats/time_in_state > "$1.freq" 2>/dev/null || :
  cat /proc/uptime > "$1.clock"
  cat /proc/stat > "$1.cpus"
  cat /proc/"$source"/task/*/stat 2>/dev/null > "$1.tasks" || :
  cat /proc/[0-9]*/stat 2>/dev/null > "$1.ps" || :
  head -1 /proc/uptime >> "$1.clock"
}
snap begin
cp "$stat" recording.json
sleep '''+str(seconds)+'''
cp "$stat" final.json
snap end
''')
    if tag.startswith('ticket'):
        r=one(r,'snap begin\ncp "$stat"', 'cp "$stat"')
        r=one(r,'\nsnap end\n','\n')
    r=one(r,'log "saved"','''log "saved"
cp "$stat" saved.json
cp /proc/meminfo saved.mem
cp "$V/service.log" service.log
for f in g50.bin priority-evidence.jsonl frame-evidence.jsonl;do if [ -s /tmp/x2v-live/"$f" ];then cp /tmp/x2v-live/"$f" "$f";fi;done''')
    r=one(r,'result=SAVED','''result=SAVED
[ "$(get dropped meta.json)" = 0 ] && [ "$(get seen meta.json)" = "$(get frames meta.json)" ] || result=SAVED_WITH_LOSS''')
    for name,src in [('trial-supervisor.sh',sup),('trial-session.sh',sess),('slot.sh',slot),('run.sh',r)]:
        (stage/name).write_text(src)
        subprocess.run(['sh','-n',stage/name],check=True)
    for name in ['view.conf','g50.so']:shutil.copyfile(out/name,stage/name)
    files=sorted(f for f in stage.iterdir() if f.name!='files.sha')
    (stage/'files.sha').write_text(''.join(sha(f)+'  '+remote+'/'+f.name+'\n' for f in files))
    with tarfile.open(out/'stage.tar','w',format=tarfile.USTAR_FORMAT) as pack:
        for f in files+[stage/'files.sha']:pack.add(f,arcname=f.name)
    print(tag,remote,seconds,sha(out/'stage.tar')[:8])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('tag')
    p.add_argument('seconds',type=int)
    a=p.parse_args()
    stage(a.tag,a.seconds)
