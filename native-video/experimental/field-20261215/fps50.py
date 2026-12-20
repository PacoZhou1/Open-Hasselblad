"""Single-session QA harness. No changes to stored profile, GUI or boot plan."""
from ui_stage import *
from pathlib import Path
import subprocess
BASE=WORK.parent/'g50'
TAG='quality5-progressive-map'
def sha(b):return hashlib.sha256(b).hexdigest()
def lines(di):return ''.join(f'{sha(b)}  {k}\n'for k,b in sorted(di.items()))
def create(tag=TAG):
    d=BASE/tag
    meta=json.loads((d/'receipt.json').read_text())
    lib=(d/'g50.so').read_bytes()
    conf=(d/'view.conf').read_bytes()
    assert sha(lib)==meta['binary'] and sha(conf)==meta['config']
    assert sha((P/M['package']).read_bytes())==M['sha256']
    dest=WORK/'50'/tag;dest.mkdir(exist_ok=True,parents=True)
    token='GROUP13_MODE21G50_X2V_QA'
    assert token.encode() in lib and b'applied=50/1' in lib
    with tarfile.open(P/M['package'])as t:
        sup=t.extractfile('payload'+M['supervisor']).read().decode()
        sess=t.extractfile('payload'+M['session']).read().decode()
    short=sha(lib)[:9]
    D='/blackbox/x2v-g50-'+short
    path='/system/lib64/libx2v_g50_'+short+'.so'
    orig=M['session'].rsplit('/',1)[0]
    assert sup.count('SESSION='+M['session'])==1
    sup=one(sup,'SESSION='+M['session'],'SESSION='+D+'/session.sh')
    a='        catalog_refresh) now; CAT_RETRY_AT=$NOW;;'
    sup=one(sup,a,a+'''
        trial_g50)
            if [ "$DESIRED:$S_SES" = photo:down ] && [ -z "$JOB" ] &&
                [ "$USB_NATIVE_HOLD" = 0 ] && [ "$PENDING_EXIT" = 0 ] &&
                [ "$PROFILE" = raw_3920_2946_30 ];then
                PROFILE=raw_3920_2946_50; FPS=50
                log "g50_trial_ram_only"
            fi;;''')

    import re
    matches=[x.start()for x in re.finditer(r'\n 30\)',sess)]
    assert len(matches)==2
    for i in reversed(matches):
        j=sess.index(';;',i)+2
        row=sess[i:j].replace(' 30)',' 50)').replace('GROUP13_MODE21D30_PRR_AF_V1',token)
        if 'X2V_OEM_DPC_PROFILE' in row:
            row=row.replace('MODE21_D30_V1','MODE21_G50_V1')
            for key,value in [('LIB',path),('LIB_SHA',sha(lib)),('CONF',D+'/view.conf'),('CONF_SHA',sha(conf))]:
                row,n=re.subn('    '+key+'=[^\n]+','    '+key+'='+value,row)
                assert n==1
        sess=sess[:j]+row+sess[j:]
    a='        30) ep_tag=GROUP13_MODE21D30_PRR_AF_V1;;'
    sess=one(sess,a,a+'\n        50) ep_tag='+token+';;')
    assert sess.count(token)==2
    # Keep the entire Z6 recovery path and use its proven QA logic.
    qa=(P/'qa_release.sh').read_text()
    qa=one(qa,'D='+orig,'D='+D)
    qa=one(qa,'R='+M['supervisor'],'R='+D+'/supervisor.sh')
    qa=one(qa,'STUB='+orig+'/launch.sh','STUB='+D+'/launch.sh')
    qa=qa.replace('20261215z4','20261215z6')
    assert 'Q='+M['supervisor'] in qa and 'want="$Q"' in qa
    stage=ROOT/'local-verification/remaining-20261214/trial-j/g3/slot.sh'
    slot=stage.read_text().replace('/blackbox/x2v-shutter-20261214j/g3',D).replace('20261214h','20261215z6')
    slot=slot.replace('/system/lib64/libx2v_g50_j_g3.so',path)
    slot=one(slot,'0e182e3d4b0c173adee8e4b77138101bfd8fe997513ed91ec044536de001aa29',sha(lib))
    slot=one(slot,' -gt 148 ]',' -gt 380 ]')
    launch=(P/'launch.sh').read_text().replace(orig,D)
    files={'g50.so':lib,'view.conf':conf,'supervisor.sh':sup.encode(),'session.sh':sess.encode(),
        'launch.sh':launch.encode(),'qa_release.sh':qa.encode(),'preflight.sh':(P/'preflight.sh').read_bytes(),
        'slot.sh':slot.encode()}
    files['runtime.sha']=lines({D+'/session.sh':files['session.sh'],D+'/supervisor.sh':files['supervisor.sh'],
        D+'/view.conf':conf,path:lib}).encode()
    files['tools.sha']=lines(files).encode()
    with tarfile.open(dest/'qa.tar','w',format=tarfile.USTAR_FORMAT)as t:
        for k,b in files.items():
            (dest/k).write_bytes(b)
            if k.endswith('.sh'):subprocess.run([ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh','-n',dest/k],check=True)
            t.add(dest/k,arcname=k)
    note=dict(where=D,lib=path,hash=sha(lib),config=sha(conf),payload=sha((dest/'qa.tar').read_bytes()),
            review=meta['name'],boot_change=False)
    (dest/'launch.json').write_text(json.dumps(note,indent=2)+'\n')
    print(note)
if __name__=='__main__':
    import sys
    create(*(sys.argv[1:]))
