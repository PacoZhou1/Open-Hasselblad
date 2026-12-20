"""Isolated, temporary comparison sessions using 14j controls. No selector."""
import sys,re,tarfile,json,subprocess,io
from prepare_test import ROOT,B,H,J,W,M,single,sha,hashes
PARENT='/blackbox/x2v-shutter-20261214j'
def build(flavour):
    if flavour not in ('g3','g5','gf','quick','usbk'):raise ValueError(flavour)
    folder=W/flavour;folder.mkdir(exist_ok=True)
    assert not (folder/'staged').exists()
    dest=PARENT+'/'+flavour
    short=flavour=='quick'
    target=ROOT/'local-verification/full50-20261214/ticketicsdepnrtailfairoff'
    aux={'preflight.sh':(W/'preflight.sh').read_bytes()}
    rt={}
    for k in ['session','supervisor']:
        assert sha((J/(k+'.sh')).read_bytes())==M['files'][PARENT+'/'+k+'.sh']
    sup=((B/'latency' if short else J)/'supervisor.sh').read_text()
    session=(J/'session.sh').read_text()
    if flavour=='usbk':
        sys.path.insert(0,str(ROOT/'native-video/experimental/usb-auto-20261214'))
        from candidate import photo_observer
        sup=photo_observer(sup)
    elif not short:
        src={'g3':B/'g50triplet','g5':B/'g50colour','gf':target}[flavour]
        d=json.loads((src/'receipt.json').read_text())
        assert d['output']==[3888,2912,50] and d['driver']==20 and d['monitor']==25
        assert d['conf']==sha((target/'view.conf').read_bytes())==sha((src/'view.conf').read_bytes())
        assert d['sha256']==sha((src/'g50.so').read_bytes())
        lib='/system/lib64/libx2v_g50_j_'+flavour+'.so'
        rt[lib]=d['sha256']
        slot=(B/'trial/module-slot.sh').read_text()
        for k,v in [('D',dest),('src',dest+'/g50.so'),('new',lib),('hex',rt[lib])]:
            slot,n=re.subn('(?m)^'+k+'=.*$',k+'='+v,slot);assert n==1
        aux.update({'slot.sh':slot.encode(),'view.conf':(src/'view.conf').read_bytes(),'g50.so':(src/'g50.so').read_bytes()})
        sup=single(sup,'raw_3920_2946_30) CODEC=prores_raw; FPS=30;;','raw_3920_2946_30) CODEC=prores_raw; FPS=50;;')
        assert session.count('\n 30)')==2
        session=session.replace('\n 30)','\n 50)')
        old='/system/lib64/libx2v_quality30_20261214j.so'
        for a,b in [(old,lib),(M['files'][old],rt[lib]),('MODE21_D30_V1','MODE21_G50_V1'),
             ('/blackbox/x2v-vot-rates-20261113g/30/imx861bqr_hb722.conf',dest+'/view.conf'),
             ('b6ccda058a0d8f31dfde9db3d6ae2c6610f766d17f677ace1f9c74b7cbfb5992',d['conf'])]:
            session=single(session,a,b)
    sup=single(sup,'SESSION='+PARENT+'/session.sh','SESSION='+dest+'/session.sh')
    for key,val in [('session.sh',session),('supervisor.sh',sup)]:
        rt[dest+'/'+key]=sha(val.encode());aux[key]=val.encode()
    switch=(W/'qa_release.sh').read_text().replace('D='+PARENT+'\n','D='+dest+'\n')
    switch=single(switch,'R='+PARENT+'/supervisor.sh','R='+dest+'/supervisor.sh')
    switch=single(switch,'STUB='+PARENT+'/launch.sh','STUB='+dest+'/launch.sh')
    # The initial USB replug test starts on stock 14h. Go directly back
    # there on restore; the older nested comparisons were started on 14j.
    if flavour!='usbk':
        switch=single(switch,'Q=/blackbox/x2v-shutter-20261214h/supervisor.sh','Q='+PARENT+'/supervisor.sh')
        switch=single(switch,'/system/lib64/libx2v_gui_motion_20261214h.so','/system/lib64/libx2v_gui_motion_20261214j.so')
    switch=single(switch,'cd "$D"\nsha256sum','cd "$D"\nsha256sum -c '+PARENT+'/runtime.sha >/dev/null\nsha256sum')
    aux['qa_release.sh']=switch.encode()
    aux['launch.sh']=(W/'launch.sh').read_text().replace(PARENT,dest).encode()
    aux['runtime.sha']=hashes(rt).encode()
    if not short and flavour!='usbk':
        series=(W/'series.sh').read_text()
        series=single(series,'[ "$(get fps "$D/meta.json")" = 30 ]','[ "$(get fps "$D/meta.json")" = 50 ]')
        refine='''cp /tmp/x2v-live/status.json "$D/pre"
[ "$(cat /tmp/x2v-live/fps)" = 50 ]
s=$(get source_pid)
grep -Fq "LIBNAME" /proc/"$s"/maps
grep -Fq "driver=20 " "$B/video/service.log"
grep -Fq "applied=50/1" "$B/video/service.log"
grep -Eq 'X2V_DPC OEM mode=MODE21_G50_V1 .*open=0 sites=[1-9]' "$B/video/service.log"
grep -q 'E_CameraKeyOption_Override(3)' "$D/during"
grep -q 'E_DriveModes_SlowBurst(6)' "$D/during"
grep -q 'E_FocusModes_Afc(4)' "$D/during"
'''.replace('LIBNAME',lib)
        series=single(series,'cp /tmp/x2v-live/status.json "$D/pre"',refine)
        after='''cp /tmp/x2v-live/status.json "$D/saved.json"
cp /tmp/x2v-live/g50.bin "$D/g50.bin"
cp /tmp/x2v-live/frame-evidence.jsonl "$D/frame-evidence.jsonl"
grep -E 'X2V_DPC |driver=20 |applied=50/1' "$B/video/service.log" |tail -12 >"$D/dpc.txt"
'''
        series=single(series,'stat -c %s "$clip"',after+'stat -c %s "$clip"')
        aux['series.sh']=series.encode()
    aux['tools.sha']=hashes({k:sha(b) for k,b in aux.items()}).encode()
    with tarfile.open(folder/'qa.tar','w',format=tarfile.USTAR_FORMAT) as a:
        for k,b in aux.items():
            (folder/k).write_bytes(b)
            if k.endswith('.sh'):subprocess.run(['sh','-n',folder/k],check=True)
            f=tarfile.TarInfo(k);f.size=len(b);f.mode=0o644
            a.addfile(f,io.BytesIO(b))
    print(flavour,sha((folder/'qa.tar').read_bytes())[:13],len(aux),flush=True)
if __name__=='__main__':
    for name in sys.argv[1:]:build(name)
