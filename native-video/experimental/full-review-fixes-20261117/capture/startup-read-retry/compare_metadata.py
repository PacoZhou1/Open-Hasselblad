from pathlib import Path
import json,hashlib,struct
H=Path(__file__).resolve().parent;R=H.parents[4];D=R/'local-verification/full-review-20261117-123814/device/candidate17g'
rows=[]
for clip,hist in [('132032',1),('132052',0)]:
 p=D/f'X2V_PRR_20261117_{clip}.video.json';d=json.loads(p.read_text())
 rows.append(dict(clip=clip,histogram=hist,source=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),frames=d['frames'],seen=d['seen'],duration=d['duration'],elapsed=d['seconds'],source_span_us=d['source_span_raw'],accepted_source_span_fps=(d['frames']-1)*1e6/d['source_span_raw'],bytes=d['bytes'],bytes_per_frame=d['bytes']/d['frames'],nominal_duration_bytes_per_second=d['bytes']/d['duration'],dropped=d['dropped'],lost=d['lost'],error=d['error'],wb=d['wb'],gain_first=d['gain_first'],gain_last=d['gain_last'],max_ms={k:d[k+'_ms_max']for k in ['copy','pre','sub','harv','write']},queue_max=d['queue_max'],rawgap={k:v for k,v in d.items()if k.startswith('raw_gap_')},prepare={k:v for k,v in d.items()if k.startswith('prepare_')}))
a,b=rows
result=dict(layer='read-only independent parse of device metadata; no new device calls',rows=rows,histoff_bytes_per_frame_change_percent=(b['bytes_per_frame']/a['bytes_per_frame']-1)*100,first_raw_gap_us=a['rawgap']['raw_gap_after_us']-a['rawgap']['raw_gap_before_us'],prepare_after_rawgap_seconds=(a['prepare']['prepare_failure_source_us']-a['rawgap']['raw_gap_after_us'])/1e6,prepare_ae_shutter_seconds=struct.unpack('<f',struct.pack('<I',a['prepare']['prepare_ae_shutter_bits']))[0],interpretation='two fault boundaries observed; one short histogram pair supports load association, not unique causality or stable 30fps proof',camera_operations=False)
(H/'throughput-comparison.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items()if k!='rows'},indent=2))
