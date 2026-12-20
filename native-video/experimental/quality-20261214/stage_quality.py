"""Bounded 24/25/30 quality trial under the current 13b product. No boot changes."""
from pathlib import Path
import sys,subprocess,json,shutil,tarfile,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'full50-20261214'))
from stage import BASE, OUT, ROOT, one, sha
LIB='/system/lib64/libx2v_quality_probe1214.so'
def stage(tag,build,fps,seconds=4,sv=108):
    assert re.fullmatch('[a-z][a-z0-9]*',tag) and re.fullmatch('[a-z][a-z0-9]*',build)
    assert fps in (24,25,30) and 3<=seconds<=15 and sv in (36,60,84,108)
    base=ROOT/'local-verification/quality-20261214'/build/str(fps)
    j=json.loads((base/'receipt.json').read_text())
    lib=base/f'quality{fps}.so'
    assert sha(lib)==j['sha256'] and j['fps']==fps and j['elf_abi_match']
    out=OUT/tag
    assert not (out/'camera-started').exists()
    remote='/blackbox/x2v-check-1214/'+tag
    d=out/'stage'
    d.mkdir(parents=True,exist_ok=True)
    sup=one((BASE/'supervisor.sh').read_text(),'SESSION=/blackbox/x2v-shutter-20261213a/session.sh','SESSION='+remote+'/trial-session.sh')
    sup=one(sup,'raw_3920_2946_30) CODEC=prores_raw; FPS=30;;',f'raw_3920_2946_30) CODEC=prores_raw; FPS={fps};;')
    orig=f'/system/lib64/libx2v_quality{fps}_20261212b.so'
    sess=(BASE/'session.sh').read_text()
    sess=one(sess,orig+'\n    LIB_SHA='+j['base'],LIB+'\n    LIB_SHA='+j['sha256'])
    old='/blackbox/x2v-13b-dark-1213b'
    slot=(BASE/'v2/slot.sh').read_text().replace(old,remote)
    slot=re.sub('(?m)^src=.*$', 'src='+remote+'/quality.so',slot)
    slot=re.sub('(?m)^new=.*$', 'new='+LIB,slot)
    slot=re.sub('(?m)^hex=.*$', 'hex='+j['sha256'],slot)
    slot=re.sub('(?m)^c [0-9a-f]{64} /system/lib64/libx2v_quality30_20261212b.so$', 'c '+j['base']+' '+orig,slot)
    assert j['base'] in slot
    r=(BASE/'v2/run.sh').read_text().replace(old,remote).replace('/system/lib64/libx2v_dpc30_test_13b.so',LIB)
    r=r[:r.index('for j in $(seq 1 120)')]+r[r.index('[ -f go ] && [ ! -e events ]'):]
    r=one(r,'[ -f go ] && ','')
    r=r.replace('sv_selected -- 108',f'sv_selected -- {sv}').replace('sv_selected = 108',f'sv_selected = {sv}')
    r=one(r,'[ "$(get fps meta.json)" = 30 ]',f'[ "$(get fps meta.json)" = {fps} ]')
    r=one(r,'stat=/tmp/x2v-live/status.json','''stat=/tmp/x2v-live/status.json
[ "$(cat /tmp/x2v-live/fps)" = %d ]
cp "$stat" pre.json
cat /proc/meminfo > pre.mem
log "source and preview"
'''%fps)
    r=one(r,'sleep 2.5','''cp "$stat" recording.json
sleep %d
cp "$stat" final.json'''%seconds)
    r=one(r,'log "saved"','''log "saved"
cp "$stat" saved.json
cp /proc/meminfo saved.mem
cp "$V/service.log" service.log
for f in quality.bin priority-evidence.jsonl frame-evidence.jsonl;do if [ -s /tmp/x2v-live/"$f" ];then cp /tmp/x2v-live/"$f" "$f";fi;done''')
    r=one(r,'result=SAVED','''grep -F 'X2V_QUALITY ' service.log > quality.txt
result=SAVED
[ "$(get dropped meta.json)" = 0 ] && [ "$(get seen meta.json)" = "$(get frames meta.json)" ] || result=SAVED_WITH_LOSS''')
    r=one(r,'exposure |grep -Fq "($1)"','exposure |grep "^exp_mode =" |grep -Fq "($1)"')
    if fps!=30:
        r=one(r,'for f in quality.bin priority-evidence.jsonl frame-evidence.jsonl;', 'for f in quality.bin;')
        r=one(r,'if [ -s /tmp/x2v-live/frame-evidence.jsonl ];then cp /tmp/x2v-live/frame-evidence.jsonl frames.jsonl;fi','')
    r=one(r,'tweaked=1\nsetmode 0','''tweaked=1
setmode 0
exposure > manual.exp
old_tv=$(sed -n 's/^tv_selected = \\([0-9]*\\)$/\\1/p' manual.exp)
[ -n "$old_tv" ] || exit 90''')
    r=one(r,'tv_selected -- 76','tv_selected -- "${old_tv:-76}"')
    if j.get('metrology'):
        assert fps==24 and not j['probe'] and j['pinned']=='8486fa7ce0b400992358ad92c445ad026a3784703accf2bae8a490ed10b2ff52'
        sess=one(sess,'export X2V_REFERENCE_IQ=', 'export X2V_BENCH_DR=pinned-xmd1-readonly-v1\nexport X2V_REFERENCE_IQ=')
        r=one(r,'log "begin"',f'''echo "{j['pinned']}  /system/lib64/libdcam_base.so" | sha256sum -c -
log "begin"''')
        r=one(r,'result=SAVED\n',r'''grep -F X2V_DR service.log > dr.txt
grep -q 'armed=1 rc=0' dr.txt
grep -q "pid=$source clip=[0-9]* samples=8 valid_file=1" dr.txt
set -- /tmp/x2v-live/dr-"$source"-*.xdr
[ "$#" = 1 ] && [ "$(stat -c %s "$1")" = 590432 ] || exit 91
cp "$1" sample.xdr
result=SAVED
''')
    for name,text in [('trial-supervisor.sh',sup),('trial-session.sh',sess),('slot.sh',slot),('run.sh',r)]:
        (d/name).write_text(text)
        subprocess.run(['sh','-n',d/name],check=True)
    shutil.copyfile(lib,d/'quality.so')
    files=sorted(f for f in d.iterdir() if f.name!='files.sha')
    assert len(files)==5
    (d/'files.sha').write_text(''.join(sha(f)+'  '+remote+'/'+f.name+'\n' for f in files))
    with tarfile.open(out/'stage.tar','w',format=tarfile.USTAR_FORMAT) as pack:
        for f in files+[d/'files.sha']:pack.add(f,arcname=f.name)
    (out/'receipt.json').write_text(json.dumps({**j,'sv':sv,'seconds':seconds,'package':sha(out/'stage.tar')},indent=2))
    print(tag,fps,sha(lib)[:12],(out/'stage.tar').stat().st_size)
if __name__=='__main__':
    stage(sys.argv[1],sys.argv[2],*map(int,sys.argv[3:]))
