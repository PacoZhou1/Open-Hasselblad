"""Summarize graphs of this firmware only. A static edge cannot prove execution."""
import re,json,sys
from ui_stage import ROOT,HERE
sys.path.insert(0,str(ROOT/'native-video/experimental/full50-20261214'))
import isp_routes as i
from elftools.elf.elffile import ELFFile
lib=i.ETC.parent/'lib64'
def symbols(path):
 with path.open('rb')as fp:
  elf=ELFFile(fp)
  return {s.name:s.entry for s in elf.get_section_by_name('.dynsym').iter_symbols() if len(s.name)>0}
plugin=next(lib.rglob('libdcam_pp_rdns_grain.so'))
def strs(p):
 return [line.decode('ascii')for line in re.findall(b'[ -~]{6,}',p.read_bytes())]
cfg=(i.ETC/'imx861bqr_hb722.conf').read_text()
parts=re.split(r'(?m)^\[',cfg)
def section(group,label):
 pref=group+':'+label+']'
 return next((p for p in parts if p.startswith(pref)),'')
groups=json.loads((i.ETC/'imx861bqr_hb722.sp').read_text())['stream_profile']['stream_groups']
sg={p['id']:p for p in groups}
def label(name):
 return re.search('template[^=]*= *([^\\n]+)',section(name,'basic'))[1].strip()

def route(name):
    streams=sg[label(name)]['streams']
    return {s['id']:[s.get('source_filter',{}).get('filter_id'),[q['filter_id']for q in s.get('sink_filters',[])]]for s in streams}
def select(name,names):
    edges=route(name)
    return {k:edges[k] for k in names.split()}
def inspect():
    normal='still_4x3_16bit'
    cht=normal+'_cht'
    assert label(normal)==label('still_4x3_14bit')==label('still_4x3_14bit_hs')=='comm_still-template-01'
    assert label(cht)=='comm_still-template-cht'
    cur=select(normal,'still_pre_x2d_calibration still_calibrated_small_raw still_calibrated_big_raw still_after_dbpc_rdns still_after_dbpc')
    assert cur['still_calibrated_big_raw'][0]=='x2d_cal_still'
    assert cur['still_after_dbpc_rdns'][0]=='reprocess_jpeg_hevc_1_1'
    alternative=select(cht,'cap_calibrated_raw cap_low_noise_raw cap_grain_raw cap_packed_stats_raw raw_shadow package_raw')
    assert alternative['package_raw'][0]=='packer_raw' and 'packer_raw' in alternative['raw_shadow'][1]
    assert alternative['cap_low_noise_raw']==['rdns_grain',['stats_packer']]
    assert 'is_bypass=true' in i.get_filter(cfg,cht,'rdns_grain')
    ref=i.assess()
    hooks=[r for j in json.loads((i.ETC/'plugins.conf').read_text())['plugins_configs']for r in j['groups']if r.get('name')=='rdns_grain']
    assert len(hooks)==1 and hooks[0]['creator'] in symbols(plugin)
    checks=['params->input_count == 1','params->output_count == 2']
    assert all(k in strs(plugin)for k in checks)
    return dict(normal=cur,cht=alternative,cht_bypass=True,plugin=hooks[0]['parameter'],contract=checks,
                playback=ref['pb'],online_proven=False,raw_test=ref['dsp']['raw_test'])
if __name__=='__main__':
    (HERE/'isp_paths.json').write_text(json.dumps(inspect(),indent=2)+'\n')
