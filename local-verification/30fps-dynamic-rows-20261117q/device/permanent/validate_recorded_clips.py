from pathlib import Path
import sys,json,struct,math
R=Path('/Users/paco/Documents/ChatGPT/哈苏');O=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'local-verification/gyro-ibis-20261117'));from device_ops import connect,q,state
import extract_sparse_frames as M
M.HERE=O;M.CASE='/blackbox/x2v-q-install-verification-20261117'
r={'recordings':{},'required_UI':'FAIL observed no playback after injected Select; not proven decode defect','publication':'NOT RUN; full rollback already complete'}
with connect(verify_identity=False) as c:
 s=state(c);assert s['photo_ready'] and s['session']=='down' and s['source_pid']==0
 for rate in [24,25,30]:
  def j(s):return json.loads((O/f'rate{rate}-{s}.json').read_text())
  v=j('video');t=j('frame-timing');a=j('before-raw');b=j('after-raw');g=j('after-GUI');s=j('after-state')
  expected=f'libx2v_vot{rate}_histogram_20261117i.so' if rate!=30 else 'libx2v_vot30_dynamicrows_20261117q.so';assert expected in (O/f'rate{rate}-maps.txt').read_text()
  assert v['fps']==rate and v['frames']>rate*2 and v['seen']==v['frames'] and all(v.get(k,0)==0 for k in ['dropped','lost','error','motion_error','raw_gap_before_id','raw_gap_after_id','prepare_failure_code'])
  assert all(x['source_gaps']==0 and x['dropped']==0 for x in t['buckets'])
  assert b['pid']==s['source_pid']==a['pid'] and b['sequence']>a['sequence'] and len(b['histogram'])==256 and all(math.isfinite(x) and x>=0 for x in b['histogram'])
  h={k:b[k]-a[k] for k in ['hist_captured','hist_reduced','hist_published','hist_busy_skips','hist_invalid','hist_stale']};assert h['hist_published']>0 and h['hist_captured']>=h['hist_reduced']>=h['hist_published'] and h['hist_busy_skips']==h['hist_invalid']==h['hist_stale']==0
  assert g['histogramEnabled'] and g['nativeHistogramOwned'] and g['nativeHistogramRequestedInterval']==-1 and g['rawHistogramValid']
  clip=(O/f'rate{rate}-clip-path.txt').read_text().strip();total=int(q(c,'stat -c %s '+clip));head=M.remote_bytes(c,clip,0,64,f'rate{rate}-mov-head');_,at,n=M.movie_layout(head,total);assert 0<n<256*1024
  moov=M.remote_bytes(c,clip,at,n,f'rate{rate}-mov-moov');(O/f'rate{rate}-mov-moov.bin').write_bytes(moov);sizes,offs,d=M.tables(moov);mdhd=M.child(M.child(M.child(M.child(moov,b'moov'),b'trak'),b'mdia'),b'mdhd');ts=struct.unpack_from('>I',mdhd,12 if mdhd[0]==0 else 20)[0];assert len(sizes)==v['frames'] and ts/d==rate
  r['recordings'][str(rate)]={'status':'PASS','clip':clip,'sourcePID':s['source_pid'],'frames':v['frames'],'seconds':v['seconds'],'drop':v['dropped'],'lost':v['lost'],'source_gaps':sum(x['source_gaps'] for x in t['buckets']),'all_buckets_zero_drop_gap':True,'native_map':expected,'histogram_delta':h,'histogram_GUI_owned':True,'MOV_samples':len(sizes),'MOV_timescale':ts,'MOV_delta':d,'observed_source_density':(v['frames']-1)*1e6/v['source_span_raw']}
(O/'three-rate-recording-validation.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps(r,ensure_ascii=False))
