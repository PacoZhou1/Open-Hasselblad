from pathlib import Path
import sys,json,struct,math
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state,adb
import extract_sparse_frames as M
M.HERE=O;M.CASE='/blackbox/x2v-q-install-verification-20261117'
r={'rates':{},'status':'RUNNING','reboot':'NOT RUN; separate root authorization required'}
def j(n):return json.loads((O/n).read_text())
def check(x,msg):
 if not x:raise AssertionError(msg)
try:
 qa=j('qa-report.json');check(qa['done']['result']=='PASS' and qa['done']['cleanup_ok']==1,'native QA did not complete')
 with connect(verify_identity=False) as c:
  s=state(c);r['current_state']=s;check(s['mode']=='photo' and s['photo_ready'] and s['source_pid']==0 and s['session']=='down','final photo')
  r['health']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state,screen_idle_timeout');check('active_error = false' in r['health'] and 'E_TemperatureStatus_Low' in r['health'],'native health')
  r['runtime']=q(c,"tr '\\000' ' ' </proc/"+str(s['supervisor_pid'])+'/cmdline');check('/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh' in r['runtime'],'q supervisor')
  r['GUI_loader']=q(c,'grep libx2v_gui_motion /proc/$(pidof camera-gui)/maps');check('libx2v_gui_motion_20261117h.so' in r['GUI_loader'],'GUI loaderh')
  for rate in [24,25,30]:
   v=j(f'rate{rate}-video.json');t=j(f'rate{rate}-frame-timing.json');a=j(f'rate{rate}-before-raw.json');b=j(f'rate{rate}-after-raw.json');g=j(f'rate{rate}-after-GUI.json');ss=j(f'rate{rate}-after-state.json')
   maps=(O/f'rate{rate}-maps.txt').read_text();expected=f'libx2v_vot{rate}_histogram_20261117i.so' if rate!=30 else 'libx2v_vot30_dynamicrows_20261117q.so'
   check(expected in maps,'actual source map '+str(rate));check(v['fps']==rate and v['frames']>rate*2,'clip frame duration '+str(rate))
   faults={k:v.get(k,0) for k in ['dropped','lost','error','motion_error','prepare_failure_code','raw_gap_before_id','raw_gap_after_id']}
   buckets=t['buckets'];middle=[x for x in buckets if x['second']>=1 and x['second']<buckets[-1]['second']]
   check(not any(x.get('source_gaps',0) or x.get('dropped',0) for x in middle),'middle continuity '+str(rate))
   check(not any(v.get(k,0) for k in ['lost','error','motion_error']),'writer error '+str(rate))
   check(b['pid']==ss['source_pid']==a['pid'] and b['sequence']>a['sequence'],'raw hist source/progress '+str(rate))
   check(len(b['histogram'])==256 and all(math.isfinite(x) and x>=0 for x in b['histogram']),'hist bins')
   counters={k:b[k]-a[k] for k in b if k.startswith('hist_') and k in a and isinstance(b[k],int) and not isinstance(b[k],bool)}
   check(counters.get('hist_published',0)>0 and counters.get('hist_captured',0)>=counters.get('hist_reduced',0)>=counters.get('hist_published',0),'fused histogram counters '+str(rate))
   check(g['histogramEnabled'] and g['nativeHistogramOwned'] and g['nativeHistogramRequestedInterval']==-1 and g['rawHistogramValid'],'GUI histogram ownership '+str(rate))
   clip=(O/f'rate{rate}-clip-path.txt').read_text().strip();total=int(q(c,'stat -c %s '+clip));head=M.remote_bytes(c,clip,0,64,f'rate{rate}-mov-head');_,at,n=M.movie_layout(head,total);check(0<n<256*1024,'moov size')
   moov=M.remote_bytes(c,clip,at,n,f'rate{rate}-mov-moov');(O/f'rate{rate}-mov-moov.bin').write_bytes(moov);sizes,offs,d=M.tables(moov);mdhd=M.child(M.child(M.child(M.child(moov,b'moov'),b'trak'),b'mdia'),b'mdhd');ts=struct.unpack_from('>I',mdhd,12 if mdhd[0]==0 else 20)[0];check(len(sizes)==v['frames'] and ts/d==rate,'MOV sample table')
   check(v['seen']==v['frames']+v['dropped']+v['lost'],'frame accounting')
   r['rates'][str(rate)]={'status':'PASS','source_pid':ss['source_pid'],'clip':clip,'native_map':expected,'video':v,'faults':faults,'buckets':buckets,'hist_delta':counters,'MOV':{'samples':len(sizes),'timescale':ts,'delta':d,'bytes':total},'kept_source_density':(v['frames']-1)*1e6/v['source_span_raw']}
  r['UI']={k:j(k+'-GUI.json') for k in ['gallery','playing','paused','playback-return','photo-menu','photo-menu-return','final']}
  check(r['UI']['gallery']['gallery'] and r['UI']['playing']['playbackPhase']=='playing' and r['UI']['paused']['playbackPhase']=='paused','Playback UI')
  check(not r['UI']['playback-return']['gallery'] and not r['UI']['playback-return']['playing'],'Playback return')
  check(r['UI']['photo-menu']['stock']!=r['UI']['photo-menu-return']['stock'],'Native photo menu transition')
  check(not r['UI']['final']['modeSwitchActive'] and r['UI']['final']['mode']=='photo','Final GUI photo')
  r['space']=q(c,'stat -f -c "%a %S" /system');r['mount']=q(c,"grep ' /system ' /proc/mounts");check(' ro,' in r['mount'],'systemro')
  r['lease']=q(c,'cat /blackbox/x2v-native-20261011/keepawake.lease;date +%s');r['wake']=q(c,'cat /sys/power/wake_lock')
 r['status']='PASS; awaiting visual review before publish'
except Exception as e:r.update(status='FAIL',error=repr(e));raise
finally:(O/'validation-report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:r[k] for k in ['status','space','health']}))
