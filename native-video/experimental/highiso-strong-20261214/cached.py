from make import *
def apply(base,out,fps):
    for f in base.glob('*.h'):shutil.copyfile(f,out/f.name)
    s=(base/'nr_rows.h').read_text()
    s=one(s,'''const uint16_t *s,
        int top_class,int bottom_class,int full,struct x2v_nr m)''',
        'uint16x8_t u,uint16x8_t d,struct x2v_nr m)')
    s=s[:s.index('    uint16x8_t u=x2v_nr_load')]+s[s.index('    uint16x8_t hpk='):]
    s=s[:s.index('static inline __attribute__((always_inline)) void x2v_nr_line')]
    body=(HERE/'cache.inc').read_text()
    (out/'nr_rows.h').write_text(s+body+'''
#ifdef X2V_HOST_ORACLE
static inline void x2v_nr_rows(const struct prr_pre *p,const uint16_t *src,uint16_t *dst,
        float black,int begin,int end,struct x2v_hist_packet *packet,struct x2v_nr m,int full){
    struct x2v_cache scratch;
    x2v_cached_rows(p,src,dst,black,begin,end,packet,m,full,&scratch);
}
#endif
#endif
''')
    s=(base/'resident.c').read_text()
    s=one(s,'static void part_rows(int part)','static struct x2v_cache caches[POOL_PARTS];\nstatic void part_rows(int part)')
    s=one(s,'if(x2v_frame_nr.iso) x2v_nr_rows(','if(x2v_frame_nr.iso) x2v_cached_rows(')
    full=int(fps==30)
    s=one(s,f',x2v_frame_nr,{full});',f',x2v_frame_nr,{full},&caches[part]);')
    (out/'resident.c').write_text(s)

def compile_case(fps,tag='rowcache',change=apply):
    base=OUT/'cross'/str(fps)
    out=OUT/tag/str(fps)
    assert not (out/'staged').exists()
    out.mkdir(exist_ok=True,parents=True)
    j=json.loads((base/'receipt.json').read_text())
    assert sha(base/'resident.c')==j['source'] and all(sha(base/k)==h for k,h in j['headers'].items())
    change(base,out,fps)
    cc,ld=j['commands']
    old=cc[-1]
    cc[cc.index('-I'):cc.index('-I')]=['-I',str(out)]
    cc[-1]=str(out/'resident.o');cc[-3]=str(out/'resident.c')
    ld[ld.index(old)]=cc[-1]
    ref=Path(ld[-1]); dest=out/ref.name
    assert sha(ref)==j['sha256']
    ld[-1]=str(dest)
    for cmd in [cc,ld]:subprocess.run(cmd,check=True,cwd=ROOT)
    assert elf_abi(ref)==elf_abi(dest)
    algorithms={'rowcache':'cross-cached','fir':'fir5','local':'fir5-body',
                'guided':'fir5-band-body','integrated':'fir5-band-body','paired':'pair-local'}
    receipt=dict(base=sha(ref),sha256=sha(dest),elf_abi_match=True,tag=tag,fps=fps,
        nr='v14-still2-'+algorithms[tag],source=sha(out/'resident.c'),headers={p.name:sha(p) for p in out.glob('*.h')},
        commands=[cc,ld])
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(fps,sha(dest)[:14],dest.stat().st_size,flush=True)
if __name__=='__main__':
    for fps in (30,25,24):compile_case(fps)
