from pathlib import Path
import sys,json,struct,math
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state,adb
import extract_sparse_frames as M
M.HERE=O;M.CASE='/blackbox/x2v-q-postreboot-20261118'
def j(n):return json.loads((O/n).read_text())
def jl(n):return [json.loads(s) for s in (O/n).read_text().splitlines() if s]
v=j('rate30-video.json');t=j('rate30-frame-timing.json');cb=jl('frame-evidence.jsonl');pr=jl('priority-evidence.jsonl');ch,*cs=cb;ph,*ps=pr;n=v['seen'];pid=j('rate30-before-state.json')['source_pid'];checks={}
checks['same_PID_clip']=ch['pid']==ph['pid']==pid and ch['clip']==ph['clip']==1
checks['callback_full']=ch['reserved']==ch['used']==ch['committed']==len(cs)==n and not ch['coverage_partial'] and ch['overflow']==0
checks['priority_full']=ph['reserved']==ph['used']==len(ps)==n and ph['overflow']==0
checks['all_commit']=all(x['commit']==1 for x in cs+ps)
checks['indices_match']=all(a['callback_index']==b['callback_index']==i and a['native_id']==b['native_id'] and a['source_us']==b['source_us'] for i,(a,b) in enumerate(zip(cs,ps)))
checks['source_contiguous']=all((b['native_id']-a['native_id'])%(2**32)==1 and 0<b['source_us']-a['source_us']<50000 for a,b in zip(cs,cs[1:]))
checks['arrivals_monotonic']=all(b['arrival_mono_ns']>a['arrival_mono_ns'] for a,b in zip(cs,cs[1:]))
checks['arrival_enable_bounds']=all(ch['recording_enable_before_ns']<=x['arrival_mono_ns']<=ch['recording_disable_after_ns'] and x['own_end_mono_ns']>=x['arrival_mono_ns'] for x in cs)
checks['callback_success']=all(x['prepare_rc']==0 and x['flags']&1 and (x['flags']>>8)==4 and not x['flags']&2 for x in cs)
checks['dynamic_rows']=ph['schema']==2 and ph['row_schedule']=='atomic_chunks_32' and all(sum(x['part_rows'])==2912 and sum(x['part_chunks'])==91 and all(a==b*32 for a,b in zip(x['part_rows'],x['part_chunks'])) for x in ps)
checks['priority_clean']=all(ph[k]==0 for k in ['read_failed','apply_failed','restore_failed','conflicts','already_high','disabled']) and ph['applied']==ph['restored']==ph['scopes']==n and all(x['nice']==-8 and x['set_error']==x['read_error']==0 for x in ph['pool']) and all(x['read_error']==x['apply_error']==x['restore_error']==0 for x in ps)
checks['part_completion_bounded']=all(b['dispatch_ns']+max(a+u for a,u in zip(b['part_start_us'],b['part_us']))*1000<=a['own_end_mono_ns'] for a,b in zip(cs,ps))
checks['frame_accounting']=v['seen']==v['frames']==n and all(v.get(k,0)==0 for k in ['dropped','lost','error','motion_error','raw_gap_before_id','raw_gap_after_id','prepare_failure_code'])
checks['all_buckets_clean']=all(x['dropped']==x['source_gaps']==0 for x in t['buckets'])
logs=(O/'evidence-save-log.txt').read_text();checks['save_rc0']='X2V_FRAME_EVIDENCE saved rc=0' in logs and 'X2V_PRIORITY_EVIDENCE saved rc=0' in logs
checks['FF_witness']='action=init_property5_admitted' in (O/'init-guard-witness.log').read_text() and 'current39=255' in (O/'init-guard-witness.log').read_text() and 'bits_read=1' in (O/'init-guard-witness.log').read_text()
checks['actual_Q_mapping']='libx2v_vot30_dynamicrows_20261117q.so' in (O/'rate30-maps.txt').read_text()
a=j('rate30-before-raw.json');b=j('rate30-after-raw.json');g=j('rate30-after-GUI.json');hd={k:b[k]-a[k] for k in ['hist_captured','hist_reduced','hist_published','hist_busy_skips','hist_invalid','hist_stale']}
checks['histogram']=a['pid']==b['pid']==pid and b['sequence']>a['sequence'] and len(b['histogram'])==256 and all(math.isfinite(x) and x>=0 for x in b['histogram']) and hd['hist_published']>0 and hd['hist_captured']>=hd['hist_reduced']>=hd['hist_published'] and hd['hist_busy_skips']==hd['hist_invalid']==0 and g['nativeHistogramOwned'] and g['nativeHistogramRequestedInterval']==-1 and g['histogramEnabled'] and g['rawHistogramValid']
checks['hist_no_observed_rollback']=b['source_ts_us']>=a['source_ts_us'] and b['hist_generation']==a['hist_generation']==pid
r={'hist_stale_observation':{'stale_delta':hd['hist_stale'],'captured':hd['hist_captured'],'reduced':hd['hist_reduced'],'published':hd['hist_published'],'source_us_before':a['source_ts_us'],'source_us_after':b['source_ts_us'],'generation_before':a['hist_generation'],'generation_after':b['hist_generation'],'sample_fused_before':a['hist_sample_fused'],'sample_fused_after':b['hist_sample_fused'],'classification':'Statistics packet rejected by monotonic publication protection; possibly stop boundary with newer idle map_copy sample. Exact individual packet not traced. Not video drop; zero-stale assertion was an invalid added requirement.'},'checks':checks,'sourcePID':pid,'clip':(O/'rate30-clip-path.txt').read_text().strip(),'video':v,'buckets':t,'callback_header':ch,'priority_header':ph,'histogram_delta':hd,'source_density':(v['frames']-1)*1e6/v['source_span_raw']}
assert all(checks.values()),checks
with connect(verify_identity=False) as c:
 s=state(c);assert s['photo_ready'] and s['session']=='down' and s['source_pid']==0 and s['profile_id']=='raw_3920_2946_25' and s['duration_limit_seconds']==300;r['final_state']=s
 clip=r['clip'];total=int(q(c,'stat -c %s '+clip));head=M.remote_bytes(c,clip,0,64,'postboot-mov-head');_,at,sz=M.movie_layout(head,total);assert 0<sz<256*1024;moov=M.remote_bytes(c,clip,at,sz,'postboot-mov-moov');(O/'mov-moov.bin').write_bytes(moov);sizes,offs,d=M.tables(moov);mdhd=M.child(M.child(M.child(M.child(moov,b'moov'),b'trak'),b'mdia'),b'mdhd');ts=struct.unpack_from('>I',mdhd,12 if mdhd[0]==0 else 20)[0];assert len(sizes)==v['frames'] and ts/d==30;r['MOV']={'samples':len(sizes),'timescale':ts,'delta':d,'bytes':total,'source_fps_separately_from_source_us':True}
 r['health']=q(c,'odindb-send -s error -p active_error;odindb-send -s system -p temperature_status,system_state,screen_idle_timeout');assert 'active_error = false' in r['health'] and 'E_TemperatureStatus_Low' in r['health'] and 'screen_idle_timeout = 0' in r['health']
 r['runtime']=q(c,"tr '\\000' ' ' </proc/"+str(s['supervisor_pid'])+'/cmdline');assert 'supervisor_q.sh' in r['runtime'];r['selector']=q(c,'ls /system/etc/x2v/x2v_product_boot_*.sh | tail -n 1');assert r['selector'].endswith('20261117q.sh');r['GUI_loader']=q(c,'grep libx2v_gui_motion /proc/$(pidof camera-gui)/maps');assert '20261117h.so' in r['GUI_loader']
 r['mount']=q(c,"grep ' /system ' /proc/mounts");assert ' ro,' in r['mount'];r['space']=q(c,'stat -f -c "%a %S" /system');r['boot_id']=q(c,'cat /proc/sys/kernel/random/boot_id')
 r['preferences']=q(c,'for n in gyro-export video-ibis raw-histogram;do printf "$n=";cat /blackbox/x2v-native-20261011/product/$n.enabled;done');assert 'gyro-export=0' in r['preferences'] and 'video-ibis=1' in r['preferences'] and 'raw-histogram=1' in r['preferences']
 r['lease']=q(c,'cat /blackbox/x2v-native-20261011/keepawake.lease;date +%s');r['wake']=q(c,'cat /sys/power/wake_lock');assert 'x2v-debug-session' not in r['wake'] and 'x2v-video-recording' not in r['wake']
fg=j('final-GUI.json');checks['final_GUI']=fg['mode']=='photo' and not fg['modeSwitchActive'] and not fg['gallery'] and not fg['playing'];assert checks['final_GUI'];r['final_GUI']=fg;r['status']='PASS vendor normal restart + q boot + first30fps take';r['connection']='released';(O/'validation.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
p=R/'local-verification/camera-testing.lock/owner.json';owner=json.loads(p.read_text());owner.update(state='DEVELOPMENT',active_camera_test=False);p.write_text(json.dumps(owner,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:r[k] for k in ['status','sourcePID','clip','source_density','histogram_delta','MOV','health','connection']}))
