"""Verify actual HB722 FlatBuffer routing. Offline, no changes to IQ or stream policy."""
import re,sys,json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'high-iso-20261213'))
from oem_iq import root,data,at,modes,ETC,IQ,schema,obs,LUT,tuning
from elftools.elf.elffile import ELFFile
def label(obj,k):
    p=obj.field(k)
    assert p
    p+=at(p)
    return data[p+4:p+4+at(p)].decode()
def vector(obj,k):
    p=obj.field(k)
    if not p:return []
    p+=at(p)
    return [at(p+4+4*i) for i in range(at(p))]
def member(obj,k,fmt='i'):
    p=obj.field(k)
    return at(p,fmt) if p else 0
def enum_values(key):
    text=re.search(r'enum '+key+r'\s*:\s*int\s*\{(.*?)\}',schema,re.S)[1]
    val=-1
    values={}
    for word in text.split(','):
        if not word.strip():continue
        member,sep,value=word.partition('=')
        val=int(value.strip(),0) if sep else val+1
        values[val]=member.strip()
    return values
def profile(node):
    return {'mode':modes[member(node,'mode','B')],'group':member(node,'topo_group')}
def route_table():
    topo=root.child('topology')
    enums=enum_values('IQ_MODULE')
    modules={label(r,'segment_name'):{k:[enums[x] for x in vector(r,k)] for k in ['module','bypass']} for r in topo.items('modules')}
    routes={}
    for r in topo.items('mode_map'):
        paths={label(s,'segment_name'):profile(s) for s in r.items('segment_map')}
        routes[label(r,'topo_name')]={**profile(r),'overrides':paths}
    return modules,routes
def exported():
    with (ETC.parent/'lib64/camera/plugins/libdcam_plugins_AIO.so').open('rb') as b:
        e=ELFFile(b)
        return {s.name for s in e.get_section_by_name('.dynsym').iter_symbols() if s['st_shndx']!='SHN_UNDEF' and s.name}

def call_names(so, names):
    """AArch64 dynamic calls only. No speculation from bare symbols, no device execution."""
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    with so.open('rb') as fd:
        e=ELFFile(fd)
        t=e.get_section_by_name('.dynsym')
        plt=e.get_section_by_name('.plt')['sh_addr']+32
        slots={plt+i*16:t.get_symbol(r['r_info_sym']).name for i,r in enumerate(e.get_section_by_name('.rela.plt').iter_relocations())}
        calls={}
        for sym in t.iter_symbols():
            if sym.name not in names:continue
            sa=sym['st_value']
            fd.seek(next(e.address_offsets(sa)))
            code=fd.read(sym['st_size'])
            calls[sym.name]=[slots[i] for op in md.disasm(code,sa) if op.mnemonic in ('b','bl') and
                    op.op_str.startswith('#') and (i:=int(op.op_str[1:],0)) in slots]
        return calls
def assess():
    modules,routes=route_table()
    pb=routes['STILL_RAW_PLAYBACK']['overrides']['frog_raw_reprocess_13-raw_writer-pb']
    assert pb=={'mode':'still1','group':2}
    assert modules['frog_raw_reprocess_13-raw_writer-pb']['module']==['MAIN_BPC','MAIN_RDNS']
    ref=(ETC/'imx861bqr_hb722.conf').read_text()
    key='frog_full_raw_to_yuv8_hiso_sp422_raw_pb'
    def get(group):
        return {k.strip():v.strip() for line in ref.split('['+key+':'+group+']',1)[1].split('\n[',1)[0].splitlines()
            if '=' in line and not line.lstrip().startswith('#') for k,v in [line.split('=',1)]}
    st=(get('perrequest_in'),get('reprocess_after_dbpc_rdns'))
    assert 'preempt_online_ctx=1' in get('filter')['reprocess_1']
    dims=[list(map(int,v['res'].split(','))) for v in st]
    assert dims==[[11836,8842],[11656,8742]] and all(v['fps']=='DCAM_FPS_0' and v['buffer_nr']=='1' for v in st)
    assert all(v['format']=='DUSS_PIXFMT_RAW16_OPAQUE' for v in st)
    test,param=[json.loads((ETC/'ppt'/('rdns-data_set_0-stress_'+n+'.json')).read_text()) for n in ('test','param_0')]
    assert test['platform']=='PP_PLATFORM_ASYNC_DSP_FRWK' and test['core_mask']==7
    lib=ETC.parent/'lib64'
    pp=lib/'libdcam_pp.so'
    plugin=next(lib.rglob('libdcam_pp_rdns_grain.so'))
    with plugin.open('rb') as fd:
        imports={s.name for s in ELFFile(fd).get_section_by_name('.dynsym').iter_symbols() if s['st_shndx']=='SHN_UNDEF'}
    deps=['pp_start_dsp_session','pp_stop_dsp_session','rdns','rdns_init','rdns_deinit','rdns_adj']
    assert set(deps)<=imports
    assert 'is_bypass=true' in get_filter(ref,'still_4x3_16bit_cht','rdns_grain')
    funcs=call_names(pp,['rdns','rdns_buff_malloc_simple','rdns_buff_malloc','proc_rdns_multi_cores'])
    assert {'proc_rdns_simple','rdns_buff_malloc_simple','proc_rdns','rdns_buff_malloc'}<=set(funcs['rdns'])
    alloc={f:funcs[f].count('pp_frame_buffer_alloc_vmem_heap_id') for f in ('rdns_buff_malloc_simple','rdns_buff_malloc')}
    assert alloc['rdns_buff_malloc_simple']>0
    enc=call_names(lib/'lib_msenc.so',['msenc_encode_rc_calc','msenc_rate_ctrl'])
    assert 'msenc_rate_ctrl' in enc['msenc_encode_rc_calc'] and 'get_histogram' in enc['msenc_rate_ctrl']
    paths={m:{k:len(tuning[m].items(k)) for k in ('main_rdns','main_bpc','sub_rdns')} for m in ('preview0','preview1','still1','still2')}
    return dict(paths=paths,applicable_to_online_raw=False,pb=dict(dims=dims,preempt=True,continuous=False),
            dsp=dict(raw_test=test['input'],platform=test['platform'],cores=test['core_mask'],bindings=deps,
                     timeout_us_not_runtime=param['baseline']['common']['timeout_us'],alloc_call_sites_not_live_counts=alloc,
                     pp_sha256=hashlib.sha256(pp.read_bytes()).hexdigest(),live_inference='unverified'),
            hardware_rate_control=['msenc_encode_rc_calc','msenc_rate_ctrl','get_histogram'])
def get_filter(config,group,key):
    lines=config.split('['+group+':filter]',1)[1].split('\n[',1)[0].splitlines()
    return next(s for s in lines if re.match(r'\s*'+re.escape(key)+r'\s*=',s))
if __name__=='__main__':
    print(json.dumps(assess(),indent=2))
