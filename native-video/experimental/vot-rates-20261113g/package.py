"""Prepare an E-derived temporary session for all three VOT rates; no install."""
from pathlib import Path
import hashlib,json,subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
E=ROOT/'releases/x2v-20261113-tracking-e/files/system/etc/x2v'
receipt=json.loads((HERE/'receipt.json').read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
remote='/blackbox/x2v-vot-rates-20261113g'
guard=HERE/'libx2v_mfguard_rates_20261113g.so'
session_name='x2v_video_session_rates_20261113g.sh'
daemon=ROOT/'local-verification/pref-quiet-read-20261113f/pref_daemon.sh'
daemon_path='/system/etc/x2v/x2v_vot_preference_daemon_20261113f.sh'
source=(E/'x2v_video_session_20261113e.sh').read_text()
source=source.replace('PREF_DAEMON=/system/etc/x2v/x2v_vot_preference_daemon_20261113b.sh','PREF_DAEMON='+daemon_path)
assert source.count('98b6f260d276e03de494e663517d4be6b3bdc4e33807d7964a2cf9ce9fc06d1e')==1
source=source.replace('98b6f260d276e03de494e663517d4be6b3bdc4e33807d7964a2cf9ce9fc06d1e',sha(daemon))
start=source.index('# This manually activated trial extends only24fps.')
end=source.index('\nSERVICE=',start)
block='''# Isolated VOT rate trial. Each rate retains its own recording objects/readout.
TRIAL_VOT=1
OBSERVER=/system/lib64/libx2v_vot_observer_20261111g_trial.so
OBSERVER_SHA=5302c43d7c273b63def13dfc955bcd9affbe4d2b40b51920db0e461a8f2ba857
GUARD=/system/lib64/'''+guard.name+'''
GUARD_SHA='''+sha(guard)+'''
case "$FPS" in
 24)
    LIB=/system/lib64/libx2v_vot24_aecache_20261113c.so
    LIB_SHA=5d25b9414f4faf04414879a63c149751a72160be1bd0a991c8423da8bfaaa1c3
    SP=/blackbox/x2v-touch-tracking-20261113-aecache-c-trial/imx861bqr_hb722.sp
    SP_SHA=631afbb11aba2252a638b7411cca59646221e1e86501da5bcfabdbb638f78dd8
    CONF=/blackbox/x2v-touch-tracking-20261113-aecache-c-trial/imx861bqr_hb722.conf
    CONF_SHA=0e3afa43b9510ea10d05a528fc75f8cef47bb46b21199c41661de7682279709e
    ;;
'''
files=[]
for v in receipt['rates']:
    rate=v['fps'];lib=Path(v['library']);directory=HERE/str(rate)
    block+=' '+str(rate)+')\n'
    for key,path,dest in [('LIB',lib,'/system/lib64/'+lib.name),
                          ('SP',directory/'imx861bqr_hb722.sp',remote+f'/{rate}/imx861bqr_hb722.sp'),
                          ('CONF',directory/'imx861bqr_hb722.conf',remote+f'/{rate}/imx861bqr_hb722.conf')]:
        block+='    '+key+'='+dest+'\n    '+key+'_SHA='+sha(path)+'\n'
        files.append({'source':str(path),'device_path':dest,'sha256':sha(path),'mode':'644'})
    block+='    ;;\n'
block+=' *) echo invalid_vot_fps >&2; exit 2;;\nesac\nVIEW=isp\nPRELOAD=$OBSERVER:$LIB:$GUARD\n'
source=source[:start]+block+source[end:]
session=HERE/session_name;assert not session.exists();session.write_text(source)
supervisor=(E/'x2v_video_supervisor_20261113e.sh').read_text()
assert supervisor.count('SESSION=$ETC/x2v_video_session_20261113e.sh')==1
supervisor=supervisor.replace('SESSION=$ETC/x2v_video_session_20261113e.sh','SESSION=$ETC/'+session_name)
sup=HERE/'supervisor-temporary.sh';assert not sup.exists();sup.write_text(supervisor)
for p in [session,sup]:subprocess.run(['sh','-n',str(p)],check=True)
for path,dest,mode in [(guard,'/system/lib64/'+guard.name,'644'),(daemon,daemon_path,'755'),(session,'/system/etc/x2v/'+session_name,'755'),(sup,remote+'/supervisor-temporary.sh','755')]:
    files.append({'source':str(path),'device_path':dest,'sha256':sha(path),'mode':mode})
selector=source[source.index('FPS=${X2V_FPS:-24}'):source.index('\nSERVICE=')]
checks=[]
for rate,graph,adapter in [(24,'mode21-c24','mode21-c-24fps'),(25,'mode21-c25','mode21-c-25fps'),(30,'mode21-d30','mode21-d-30fps')]:
    script='set -u\nETC=/system/etc/x2v\nLIVE=/does-not-exist\nX2V_FPS='+str(rate)+'\nset -- enter\n'+selector+'\nprintf "%s\\n" "$GRAPH" "$ADAPTER" "$TRIAL_VOT" "$GUARD" "$LIB" "$CONF" "$PRELOAD"\n'
    result=subprocess.run(['sh','-c',script],capture_output=True,text=True,check=True).stdout.splitlines()
    assert result[0:3]==[graph,adapter,'1'],result
    assert result[3]=='/system/lib64/'+guard.name
    checks.append({'fps':rate,'graph':result[0],'adapter':result[1],'lib':result[4],'conf':result[5],'passed':True})
manifest={'version':'20261113g-vot-rates','temporary_only':True,'permanent_boot_changed':False,
          'session_name':session_name,'supervisor_source':str(sup),'supervisor_device':remote+'/supervisor-temporary.sh',
          'gui':'unchanged E GUI/loader','files':files,'selector_checks':checks,
          'library_receipt':str(HERE/'receipt.json'),'camera_executed':False,
          'recording_parent_unchanged':True,'ML_requested_fps':'same as parent, requires real delivery measurement',
          'exposure_cache':'native getter caller only, same E cache ABI',
          'preference_daemon':'quiet-read F, same ownership/generation semantics'}
(HERE/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'files':len(files),'selector_checks':checks,'installed':False}))
