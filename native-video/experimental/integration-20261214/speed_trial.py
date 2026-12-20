"""Vary only the PRR command path on the USB-dialog trial. No boot change."""
from prepare_test import ROOT,J,B,W,sha,M,hashes,single
import subprocess,sys,io,tarfile,json,re
EX=ROOT/'native-video/experimental'
sys.path[:0]=[str(EX/'usb-auto-20261214'),str(EX/'record-response-20261214/latency')]
import dialog,candidate_latency

def package(name='quicka'):
    transition=bool(re.fullmatch('turn[a-z]',name))
    assert transition or name in ('quicka','quickb','speed','speedx','sfast','weave')
    d=W/name; d.mkdir(exist_ok=True)
    assert not (d/'staged').exists()
    src=W/'usbl'
    assert sha((src/'qa.tar').read_bytes())==(src/'staged').read_text().strip()
    prev='/blackbox/x2v-shutter-20261214j/usbl'
    dest=prev[:-4]+name
    prepared=(src/'supervisor.sh').read_text()
    def same_ui(s):
        for k in ['LOADER=','LOADER_SHA=','until [ "$(getprop init.svc.camera-service)"']:
            s=single(s,next(a for a in s.splitlines() if a.startswith(k)),
                     next(a for a in prepared.splitlines() if a.startswith(k)))
        return s
    original=candidate_latency.sources()[0]
    assert same_ui(dialog.patch_supervisor(original))==prepared
    s=prepared if name=='weave' or transition else same_ui(dialog.patch_supervisor(candidate_latency.build(parallel=name!='quicka')))
    if transition and name>='turnh':
        s=same_ui(dialog.patch_supervisor(candidate_latency.build(parallel=True)))
    switch=(src/'qa_release.sh').read_text().replace(prev,dest)
    switch=single(switch,'Q=/blackbox/x2v-shutter-20261214h/supervisor.sh','Q='+prev+'/supervisor.sh')
    switch=single(switch,'libx2v_gui_motion_20261214h.so','libx2v_gui_motion_20261214l.so')
    switch=single(switch,'cd "$D"\nsha256sum','cd "$D"\nsha256sum -c '+prev+'/runtime.sha >/dev/null\nsha256sum')
    payload={'supervisor.sh':s.encode(),'launch.sh':(src/'launch.sh').read_text().replace(prev,dest).encode(),
             'preflight.sh':(src/'preflight.sh').read_bytes(),'qa_release.sh':switch.encode()}
    runtime={}
    if transition:
        sys.path.insert(0,str(EX/'transition-20261214'))
        from patch import patch
        p='/blackbox/x2v-shutter-20261214j/session.sh'
        old=(J/'session.sh').read_bytes();assert sha(old)==M['files'][p]
        if name=='turna':
            session=patch(old.decode())
        else:
            if name=='turnb':import rapid
            elif name=='turnc':import roundc as rapid
            else:
                if name in ('turnd','turne'):import typed as rapid
                elif name=='turng':import pipeline as rapid
                else:import fast as rapid
                assert sha((B/'transition/reader/x2v_state').read_bytes())==rapid.SHA
                runtime[rapid.READER]=rapid.SHA
            session=rapid.session(old.decode())
            s=rapid.supervisor(s)
        if name>='turne':
            from init_rates import TRIAL
            slot=(EX/'transition-20261214/rates_slot.sh').read_text().replace('@FOLDER@',dest)
            for rate in (24,25):
                old_lib=f'/system/lib64/libx2v_quality{rate}_20261214j.so'
                new_lib=old_lib.replace('20261214j','20261214e2')
                cert=json.loads((TRIAL/str(rate)/'receipt.json').read_text())
                lib=f'quality{rate}.so'
                data=(TRIAL/str(rate)/lib).read_bytes()
                assert sha(data)==cert['sha256'] and cert['parent']==M['files'][old_lib]
                assert cert['driver']==17 and json.loads(cert['host'])['checks']==297
                if name=='turne':
                    slot=single(slot,'@'+str(rate)+'@',sha(data))
                    payload[lib]=data
                session=single(single(session,old_lib,new_lib),cert['parent'],sha(data))
                runtime[new_lib]=sha(data)
            if name=='turne':payload['slot.sh']=slot.encode()
        payload['session.sh']=session.encode()
        payload['supervisor.sh']=single(s,'SESSION='+p,'SESSION='+dest+'/session.sh').encode()
        runtime[dest+'/session.sh']=sha(payload['session.sh'])
    if name in ('turni','turnj','turnk','turnl','turnm'):
        cat=EX/'transition-20261214/catalog'
        payload['flat.awk']=(cat/'flat.awk').read_bytes()
        runtime[dest+'/flat.awk']=sha(payload['flat.awk'])
        insert='INDEX_AWK='+dest+'/flat.awk\n'+(cat/'flat.inc').read_text()
        payload['supervisor.sh']=single(payload['supervisor.sh'].decode(),'\nwrite_catalog() {',
                                        '\n'+insert+'catalog_legacy() {').encode()
    if name in ('turnl','turnm'):
        import reserved
        reserved.apply(payload,runtime,dest,(B/'trial/module-slot.sh').read_text())
    if name=='turnk':
        from post import shorten
        payload['supervisor.sh']=shorten(payload['supervisor.sh'].decode()).encode()
    if name=='turnj':
        import prepared as eager
        eager.apply(payload,runtime,dest,30)
    if name=='weave':
        # Compare unmodified 14j against a read-only capture tap. Keep all
        # command handling and the camera's on-boot installation unchanged.
        probe=B/'weave-pair'
        info=json.loads((probe/'receipt.json').read_text())
        prev_lib='/system/lib64/libx2v_quality30_20261214j.so'
        new_lib='/system/lib64/libx2v_diag_weave30_20261214.so'
        assert M['files'][prev_lib]==info['parent']
        data=(probe/'quality30.so').read_bytes()
        assert info['trial_only'] and info['sha256']==sha(data) and info['elf_abi_match']
        slot=(B/'trial/module-slot.sh').read_text()
        for k,v in [('D',dest),('src',dest+'/weave.so'),('new',new_lib),('hex',info['sha256'])]:
            slot,n=re.subn('(?m)^'+k+'=.*$',k+'='+v,slot);assert n==1
        p='/blackbox/x2v-shutter-20261214j/session.sh'
        old=(J/'session.sh').read_bytes();assert sha(old)==M['files'][p]
        session=single(single(old.decode(),prev_lib,new_lib),info['parent'],info['sha256'])
        payload.update({'slot.sh':slot.encode(),'weave.so':data,'session.sh':session.encode(),
                        'supervisor.sh':single(s,'SESSION='+p,'SESSION='+dest+'/session.sh').encode()})
        runtime.update({new_lib:sha(data),dest+'/session.sh':sha(payload['session.sh'])})
    runtime[dest+'/supervisor.sh']=sha(payload['supervisor.sh'])
    payload['runtime.sha']=hashes(runtime).encode()
    payload['tools.sha']=hashes({k:sha(b) for k,b in payload.items()}).encode()
    with tarfile.open(d/'qa.tar','w',format=tarfile.USTAR_FORMAT) as tar:
        for k,b in payload.items():
            (d/k).write_bytes(b)
            if k.endswith('.sh'):subprocess.run(['sh','-n',d/k],check=True)
            f=tarfile.TarInfo(k);f.mode=0o644;f.size=len(b)
            tar.addfile(f,io.BytesIO(b))
    print(name,sha((d/'qa.tar').read_bytes())[:16])
if __name__=='__main__':package(*sys.argv[1:])
