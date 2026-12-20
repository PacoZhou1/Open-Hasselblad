"""Offline only. G50 guarded references plus one change per variant."""
import os,json,subprocess,sys,shutil
from pathlib import Path
from prepare_pair import SRC,HERE,ROOT,OUT,pair
from build import one,sha,elf_abi
rec=HERE.parent/'recording-incident-20261215'
def guarded_source(original):
    # These frozen builders each import a different top-level build.py.
    return subprocess.check_output([sys.executable,'-B','-c',
        'import sys,make_receiver as w;sys.stdout.write(w.hook(sys.stdin.read()))'],
        input=original,text=True,cwd=rec/'w')
old=ROOT/'local-verification/remaining-20261214'
def make(name,slots=False,math=False,taps=3,high=False,optical=False):
    combined=slots and math and high and optical and taps==3 and name=='combined'
    assert slots+math+high+optical+(taps!=3)<=1 or combined
    parent=old/('g50triplet' if taps==3 else 'g50colour')
    doc=json.loads((parent/'receipt.json').read_text())
    assert doc['sha256']==sha(parent/'g50.so')
    assert doc['output']==[3888,2912,50] and doc['monitor']==25 and doc['driver']==20
    assert sha(parent/'view.conf')==doc['conf']==sha(old/'g50triplet/view.conf')
    assert sha(rec/'t/owner.h')==json.loads((ROOT/'local-verification/recording-incident-20261215/w/receivers.json').read_text())['owner']
    dest=OUT/'candidates'/name
    dest.mkdir(exist_ok=True,parents=True)
    original=(parent/'resident.c').read_text()
    text=guarded_source(original)
    # Explicitly separate the experimental receiver from the stock D30 entry.
    text=one(text,'#define RESIDENT_TOKEN "GROUP13_MODE21D30_PRR_AF_V1"',
                  '#define RESIDENT_TOKEN "GROUP13_MODE21G50_X2V_QA"')
    assert text.index('if (!x2v_capture_owner())')<text.index('int e = hook_bind();')
    assert text.count('x2v_capture_camera_meta(&clip_camera)')==2
    if high:
        holdout=json.loads((OUT/'holdout.json').read_text())
        guard=json.loads((OUT/'high-speed.json').read_text())['both']
        assert guard['header']==holdout['both']['header']==sha(OUT/'selected_nr.h')
        assert guard['checks'] and holdout['both']['q'][2]<1
        shutil.copyfile(parent/'fused_nr.h',dest/'fused_nr.h')
        shutil.copyfile(OUT/'selected_nr.h',dest/'nr_rows.h')
    if math:
        assert json.loads((OUT/'row-test.json').read_text())['hash']==sha(HERE/'centered.h')
        if high:
            # The high path already brings the exact same math inline.
            # Check the shared text, then emit only the low-ISO caller.
            hdr=(HERE/'centered.h').read_text()
            shared=hdr[hdr.index('static inline int mid_safe'):hdr.index('static inline int mid_compatible')]
            assert (dest/'nr_rows.h').read_text().count(shared)==1
            (dest/'centered.h').write_text(one(hdr,shared,''))
        text=one(text,'#include "fused_nr.h"','#include "fused_nr.h"\n#include "centered.h"')
        text=one(text,'else x2v_fused_rows(&fused_pre_ops,','else mid_rows(&fused_pre_ops,')
    if optical:
        report=json.loads((OUT/'black.json').read_text())
        assert report['sha256']==sha(HERE/'ob_packed.h')
        assert len(report['camera_raw'])>=4 and report['tests_per_variant']==140
        text=one(text,'#include "fused_nr.h"','#include "fused_nr.h"\n#define OB_BANKS 2\n#include "ob_packed.h"')
        text=one(text,'? g50_black(&pre,src,histogram_packet)','? ob_packed(&pre,src,histogram_packet)')
    (dest/'resident.c').write_text(text)
    cc,ld=doc['commands'][-2:]
    assert Path(cc[-3])==parent/'resident.c'
    idx=cc.index('-I')
    cc[idx:idx]=['-I',str(parent),'-I',str(HERE),'-I',str(rec/'t')]
    ld[ld.index(cc[-1])]=str(dest/'resident.o')
    cc[-1]=str(dest/'resident.o')
    cc[-3]=str(dest/'resident.c')
    ld[-1]=str(dest/'g50.so')
    if slots:
        raw=pair.prepare()
        src=dest/'prr_enc.c'
        src.write_text(raw)
        assert sha(src)==json.loads((OUT/'receipt.json').read_text())['source']
        enc=doc['commands'][2]
        assert Path(enc[-3]).name=='prr_enc.c'
        ld[ld.index(enc[-1])]=str(dest/'prr_enc.o')
        enc[-3]=str(src)
        enc[-1]=str(dest/'prr_enc.o')
        subprocess.run(enc,check=True,cwd=ROOT)
    for cmd in (cc,ld):
        assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
        subprocess.run(cmd,check=True,cwd=ROOT)
    new=dest/'g50.so'
    raw=new.read_bytes()
    assert all(key in raw for key in (b'applied=50/1',b'MODE21_G50_V1',b'X2V_MODE21_G_50FPS',b'GROUP13_MODE21G50_X2V_QA',b'X2V_CAPTURE owner='))
    orig=elf_abi(parent/'g50.so')
    latest=elf_abi(new)
    assert orig[:2]==latest[:2] and set(latest[2])-set(orig[2])=={'unsetenv'}
    shutil.copyfile(parent/'view.conf',dest/'view.conf')
    data=dict(name=name,parent=doc['sha256'],binary=sha(new),config=doc['conf'],source=sha(dest/'resident.c'),
        camera_tested=False,driver=20,geometry=doc['output'],monitor=25,owner=True,wb_fast=True,
        rb=taps,high=high,packed_ob=optical,slot_notification=slots,centered=math)
    (dest/'receipt.json').write_text(json.dumps(data,indent=2)+'\n')
    print(name,data['binary'][:14],flush=True)
    return data
def run():
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    cases=[make('reference'),make('slots',slots=True),make('rows',math=True),make('colour5',taps=5),make('nr_rows',high=True),
           make('black',optical=True),make('combined',slots=True,math=True,high=True,optical=True)]
    assert len({v['binary'] for v in cases})==7
    assert cases[0]['source']==cases[1]['source']
    (OUT/'comparisons.json').write_text(json.dumps(cases,indent=2)+'\n')
if __name__=='__main__':run()
