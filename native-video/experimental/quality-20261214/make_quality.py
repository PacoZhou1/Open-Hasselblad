"""Rebuild the three 13b handlers from their individual, verified build receipts."""
from pathlib import Path
import sys,shutil,json,re,hashlib,subprocess
HERE=Path(__file__).resolve().parent
EX=HERE.parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/quality-20261214'
R=ROOT/'local-verification/quality-20261212'
sys.path.insert(0,str(EX/'standby-usb-noise-20261209/dpc'))
from build_multirate_oem_candidate import one,sha,elf_abi
from profile import emit
OEM=EX/'standby-usb-noise-20261209/oem'
OLD=ROOT/'local-verification/oem-dark-13b-20261213'
P=EX/'full50-20261214'
SN=EX/'x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental'
def baseline(fps):
    base=R/('slot-w3fkwg1s' if fps==30 else 'build-k1ct4y_r')/str(fps)
    rec=json.loads((base/'receipt.json').read_text())
    assert sha(Path(rec['output']))==rec['sha256']
    assert 'libx2v_quality%d_20261212b.so\n    LIB_SHA=%s'%(fps,rec['sha256']) in (OLD/'session.sh').read_text()
    assert sha(base/'resident.c')==rec['candidate_source_sha256']
    assert sha(OEM/'oem_spotmap.c')==rec['oem_source_sha256']
    for src,h in rec['main_reused_objects'].items():
        assert sha(Path(src))==h
    return base,rec
def improve(t,fps,probe):
    source='#include "fused_nr.h"\n'+('#include "capture.h"\n' if probe else '')
    mark='/* ---------- preprocess pool ---------- */'
    t=one(t,mark,source+mark)
    f='int rc=x2v_dpc_repair(raster,stride,stride*pre.g.height,dpc_sites,dpc_count,dpc_patch,&changed);'
    t=one(t,f,f+'''
    if (!rc && changed) {
        nr_fixes+=(unsigned)changed;
        nr_deps+=(unsigned)x2v_refresh_dependents(raster,stride,stride*pre.g.height,
            dpc_sites,dpc_count,dpc_patch,TOOLS_FPS,pre.class_first);
    }''')
    t=one(t,'static void arm_oem_dpc_clip(void)\n{','static void arm_oem_dpc_clip(void)\n{\n    nr_reset();'+('\n    x2v_nobs=0;' if probe else ''))
    t=one(t,'    report_oem_dpc_first();\n    pthread_mutex_lock(&S.mu);',
          '    report_oem_dpc_first();\n    nr_report();\n'+('    x2v_save_quality();\n' if probe else '')+'    pthread_mutex_lock(&S.mu);')
    t=one(t,'float black=x2v_fused_black(&fused_pre_ops,&pre,src,histogram_packet);',
         '''float black=(!histogram_packet || (x2v_hist_validate_pre(histogram_packet,&pre)&&!histogram_packet->nob))
          ? g50_black(&pre,src,histogram_packet) : x2v_fused_black(&fused_pre_ops,&pre,src,histogram_packet);''')
    call='        preprocess(src, enc.fr[fs].va, black, histogram_packet);'
    t=one(t,call,'        nr_clock(u32(frame,0xb4),u64(frame,0x30));\n'+call)
    t=one(t,'P.src = src; P.dst = dst;', 'nr_pick(black);\n    P.src = src; P.dst = dst;')
    call,=re.findall(r'x2v_fused_rows\(&fused_pre_ops,.*?;',t)
    line=call[call.index('&pre,'):].replace('P.black,','P.black,',1)
    line=line.replace('P.histogram_packet);','P.histogram_packet,x2v_frame_nr,'+str(int(fps==30))+');')
    t=one(t,call,'if(x2v_frame_nr.iso) x2v_nr_rows('+line+'\n        else '+call)
    if probe:
        call='oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4));'
        t=one(t,call,'x2v_collect(src,enc.fr[fs].va,u32(frame,0xb4),black,TOOLS_FPS==30);\n        '+call)
    return t

def encoder():
    src=SN/'prores-raw-encoder/prr_enc.c'
    assert sha(src)=='1e734851ab7667319c6d85f707069a04fadd9674eb8b138c4b872632f07627b0'
    enc=src.read_text()
    enc=one(enc,'e->ics_bytes, 0)))','e->ics_bytes, PRR_MEM_CACHED)))')
    enc=one(enc,'memset(iva, 0, e->ics_bytes);','''memset(iva, 0, e->ics_bytes);
        if ((rc=duss_hal_mem_sync(f->ibuf,2))) return rc;''')
    enc=one(enc,'struct prr_frame_slot *f = &e->fr[slot];','''struct prr_frame_slot *f = &e->fr[slot];
    if (duss_hal_mem_sync(f->ibuf,1)) {
        pthread_mutex_lock(&e->mu);
        f->busy=0;
        pthread_cond_broadcast(&e->cv);
        pthread_mutex_unlock(&e->mu);
        return -EIO;
    }''')
    return one(enc,'for (int k = 0; k < 2; k++)\n                    if (p->span[k])',
        '''for (int k=0;k<2;k++) {
                    uint64_t len=((uint64_t)p->span[k]+4095)&~4095ull;
                    p->span[k]=(uint32_t)(len<e->stream_bytes?len:e->stream_bytes);
                }
                for (int k = 0; k < 2; k++)
                    if (p->span[k])''')

def build(fps,tag,probe=True):
    assert re.fullmatch('[a-z0-9]+',tag)
    base,j=baseline(fps)
    out=OUT/tag/str(fps)
    out.mkdir(parents=True,exist_ok=True)
    assert not (out/'camera-started').exists()
    emit(out)
    for f in (HERE/'noise.h',HERE/'capture.h',HERE/'fused_nr.h',P/'optical.h',EX/'high-iso-20261213/dependent_rows.h'):
        shutil.copy2(f,out/f.name)
    shutil.copy2(HERE/'rows.h',out/'nr_rows.h')
    t=improve((base/'resident.c').read_text(),fps,probe)
    enc=encoder()
    if tag.startswith(('fast','release3')) and fps==30:
        from fast_d import patch
        t=patch(t,out,one,j)
        enc=one(enc,'e->frame_bytes, PRR_MEM_CACHED','e->frame_bytes, 0')
    elif tag.startswith(('fast','release3')) and fps in (24,25):
        from fast_d import divide_c
        t=divide_c(t,out,one)
        hdr=out/'fused_nr.h'
        c=hdr.read_text()
        c=one(c,'static void nr_clock(','''struct nr_drop_event { unsigned index,previous,current; uint64_t gap; };
static struct nr_drop_event nr_events[16];
static void nr_clock(''')
        c=one(c,'if(id!=nr_last+1u)nr_breaks++;','''if(id!=nr_last+1u) {
            if(nr_breaks<16)nr_events[nr_breaks]=(struct nr_drop_event){nr_id_count-1,nr_last,id,stamp-nr_end_us};
            nr_breaks++;
        }''')
        c=one(c,'static void nr_report(void){',r'''static void nr_report(void){
    for(unsigned k=0;k<nr_breaks&&k<16;k++)
        fprintf(stderr,"X2V_GAP index=%u before=%u after=%u us=%llu\n",
            nr_events[k].index,nr_events[k].previous,nr_events[k].current,(unsigned long long)nr_events[k].gap);''')
        hdr.write_text(c)
    if tag in ('fast3','fast4'):
        # Preserve the v14 curve, quantization, histograms and 13b ownership.
        # Vectorize four adjacent blocks with a bounded lookahead. No extra
        # workers, frame slots or full frame surfaces.
        sys.path.insert(0,str(P))
        import exact_mix
        exact_mix.install(out,one)
        exact_mix.contiguous(out,one)
        if tag=='fast4' and fps==30:
            # One descheduled helper delayed the dispatch barrier by 78 ms
            # on D30 (native 1013). Only adjust our three normal row workers.
            scope=out/'priority_scope.h'
            scope.write_text(one(scope.read_text(),
                'int rc=X2V_PRIORITY_SET(PRIO_PROCESS,(id_t)tid,-8);',
                'int rc=X2V_PRIORITY_SET(PRIO_PROCESS,(id_t)tid,-10);'))
    (out/'resident.c').write_text(t)
    (out/'prr_enc.c').write_text(enc)
    commands=[]
    def run(c):
        commands.append([str(a) for a in c])
        subprocess.run(commands[-1],check=True,cwd=ROOT)
    ld=j['commands'][-1][:]
    target=out/f'quality{fps}.so'
    ld[-1]=str(target)
    for key,src in [('resident.o','resident.c'),('24-prr_enc.c.o' if fps==30 else '23-prr_enc.c.o','prr_enc.c')]:
        obj,=[p for p in ld if Path(p).name==key]
        cc=j['commands'][0][:]
        idx=cc.index('-I')
        cc[idx:idx]=['-I',out,'-I',base]
        if tag in ('fast3','fast4') and src=='resident.c':
            cc.insert(idx,'-mtune=cortex_a55')
        cc[cc.index('-c')+1]=out/src
        cc[-1]=out/key
        run(cc)
        ld[ld.index(obj)]=out/key
    run(ld)
    a,b=elf_abi(Path(j['output'])),elf_abi(target)
    assert a==b,(set(b[2])-set(a[2]),set(a[2])-set(b[2]))
    assert ('/quality.bin' in str(target.read_bytes()))==probe
    log=dict(tag=tag,fps=fps,probe=probe,base=j['sha256'],sha256=sha(target),elf_abi_match=True,commands=commands)
    (out/'receipt.json').write_text(json.dumps(log,indent=2))
    print(fps,log['base'][:9],log['sha256'][:12],target.stat().st_size)
if __name__=='__main__':
    for rate in (24,25,30):build(rate,sys.argv[1],'--release' not in sys.argv)
