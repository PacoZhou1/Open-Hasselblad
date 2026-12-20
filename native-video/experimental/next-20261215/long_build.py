"""Build the extra G50 test receiver from the verified combined source."""
from g50_variants import *
FIR=HERE.parent/'highiso-strong-20261214'
MAP='/blackbox/x2v-native-20261011/product/mode21-extra-v1.bin'
def inject(tag):
    parent=old/'g50triplet'
    base=OUT/'candidates/combined'
    record=json.loads((base/'receipt.json').read_text())
    assert record['source']==sha(base/'resident.c') and record['binary']==sha(base/'g50.so')
    assert json.loads((OUT/'pass.json').read_text())['receiver']==record['binary']
    doc=json.loads((parent/'receipt.json').read_text())
    assert record['parent']==doc['sha256']
    text=(base/'resident.c').read_text()
    assert tag in ('clock','quality5','quality5-map','clock-map','quality5-shadow-map','quality5-source-map','quality5-progressive-map')
    side=OUT/tag
    side.mkdir(exist_ok=True)
    # Inject into the existing reservation. Never count again in the worker.
    trace=(parent/'frame_evidence.h').read_text()
    trace=one(trace,'#define X2V_FE_CAPACITY 4096u',
              '#define X2V_FE_CAPACITY 4096u\n#include "long_ids.h"')
    trace=one(trace,'if(n>=X2V_FE_CAPACITY) {','''if(n>=X2V_FE_CAPACITY) {
        x2v_tail_push(n,id,source_us,shape);''')
    (side/'frame_evidence.h').write_text(trace)
    anchor='        int priority_rc=priority_save('
    assert text.index('recording_disable_after_ns=now_ns();')<text.rindex('while (atomic_load(&S.in_flight))')<text.index(anchor)
    text=one(text,anchor,'''        int clock_rc=x2v_tail_finish(LIVE_DIR "/g50-ids.bin",
            atomic_load(&frame_evidence.reserved),(unsigned)getpid(),atomic_load(&S.clip),
            S.clip_begin_ns,recording_enable_before_ns,recording_disable_after_ns);
        fprintf(stderr,"G50 tail clock rc=%d\\n",clock_rc);
'''+anchor)
    if tag.endswith('-map'):
        proof=json.loads((OUT/'map.json').read_text())
        assert proof['levels']['2048']['sites']>0 and proof['levels']['2048']['best_shifted_control']==0
        text=one(text,'#include "oem_spotmap.h"','#include "oem_spotmap.h"\n#include "body_map.h"')
        text=one(text,'    if (err) dpc_count=0;',f'''    if (err) dpc_count=0;
    const size_t base_sites=dpc_count;
    int additions=x2v_local_load(dpc_sites,&dpc_count,"{MAP}");
    fprintf(stderr,"X2V_DPC supplement base=%zu additions=%d effective=%zu\\n",base_sites,additions,dpc_count);''')
        text=one(text,'X2V_DPC_MODE,err,dpc_count,(unsigned)','X2V_DPC_MODE,err,base_sites,(unsigned)')
        assert text.index('int additions=')<text.index('g50_index(&lut')<text.index('atomic_store_explicit(&preview_count,dpc_count,')
    if tag in ('quality5-source-map','quality5-shadow-map','quality5-progressive-map'):
        from shadow_source import configure_shadow
        text=configure_shadow(text,side,old/'g50colour',one,tag!='quality5-source-map')
        if tag=='quality5-progressive-map':
            from shadow_source import progressive
            progressive(side,50,one)
    (side/'resident.c').write_text(text)
    return side,base,doc,record

def build(tag='clock'):
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    side,base,doc,record=inject(tag)
    filters=old/('g50colour' if tag.startswith('quality5') else 'g50triplet')
    assert sha(filters/'resident.c')==sha(old/'g50triplet/resident.c')
    cc,ld=doc['commands'][-2:]
    idx=cc.index('-I')
    cc[idx:idx]=['-I',str(base),'-I',str(filters),'-I',str(HERE),'-I',str(rec/'t'),'-I',str(FIR)]
    ld[ld.index(cc[-1])]=str(side/'resident.o')
    ld[ld.index(doc['commands'][2][-1])]=str(base/'prr_enc.o')
    cc[-3]=str(side/'resident.c');cc[-1]=str(side/'resident.o')
    ld[-1]=str(side/'g50.so')
    for cmd in (cc,ld):
        assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
        subprocess.run(cmd,check=True,cwd=ROOT)
    new=side/'g50.so'
    after,prior=elf_abi(new),elf_abi(base/'g50.so')
    assert after[:2]==prior[:2]
    changed=set(after[2])^set(prior[2])
    if tag in ('quality5-source-map','quality5-shadow-map','quality5-progressive-map'):
        allowed={'fseeko','ftello','fread','fgetc','ferror'}
        assert changed<=allowed,changed
    else:assert changed<=({'fseeko','ftello','fread'} if tag.endswith('-map') else set()),changed
    assert (MAP.encode() in new.read_bytes())==tag.endswith('-map')
    assert b'g50-ids.bin' in new.read_bytes()
    assert sha(base/'view.conf')==record['config']
    shutil.copyfile(base/'view.conf',side/'view.conf')
    result=dict(record,name=tag,parent=record['binary'],source=sha(side/'resident.c'),
                rb=5 if tag.startswith('quality5') else 3,extra_input=tag.endswith('-map'),
                mix=sha(filters/'noise.h'),point_mix=sha(filters/'local_mix.h'),
                tail=sha(HERE/'long_ids.h'),callback=sha(side/'frame_evidence.h'),
                binary=sha(new),frame_id_limit=92160,extra_static=1056768)
    if tag in ('quality5-source-map','quality5-shadow-map','quality5-progressive-map'):result.update(extra_rule=sha(HERE/'shadow.h'),dpc=sha(side/'input_dpc.h'),shadow=tag!='quality5-source-map',progressive=tag=='quality5-progressive-map')
    (side/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print(tag,result['binary'][:14],flush=True)
if __name__=='__main__':
    for option in sys.argv[1:] or ['clock']:build(option)
