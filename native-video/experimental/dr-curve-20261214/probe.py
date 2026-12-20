"""Generate offline, compile-only ARM64 recording probes from pinned 13b sources.

Run from project root. No target access, no production edits, no install files.
A device test still requires the camera owner's verified XMD contract and a
separate temporary build. This script never invokes a command from a receipt.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from candidate import HERE, ROOT, OUT, check, h

Q=ROOT/'local-verification/quality-20261212'
BUILDS={24:'build-k1ct4y_r',25:'build-k1ct4y_r',30:'slot-w3fkwg1s'}
XMD=HERE.parent/'rx25_async_writer/candidate'
PINS={
    24:'7dc333b97e88f643efb442db2a5dbf4a22d7b371e42d6edb4bf0c550f6f937e4',
    25:'06b8828a112a32a7f3c8f6cf618aa74356ffb16da84c4e5ac4a81d603c431f6b',
    30:'3fbcc9856cd483906e225b325af14faa0725adcfbfa1a89a062c5f15b15a9efb',
}
BASE=['-target','aarch64-linux-gnu','-std=c11','-Wall','-Wextra','-Werror','-fPIC',
      '-O2','-fno-stack-protector','-g0','-fno-builtin-memcmp','-ffunction-sections',
      '-fdata-sections','-D_GNU_SOURCE','-DX2V_ANDROID']
DEFS=['-DX2V_ENABLE_VOT_COPY=1','-DX2V_DEBUG_VOT_TRANSPORT=1','-DX2V_SHAPE=2',
      '-DX2V_ENABLE_MODE21_PROFILE=1','-DX2V_ALLOW_MODE21_START=1','-DX2V_CAPTURE_FAULT_DIAGNOSTICS=1']
IF='#if defined(X2V_BENCH_DR) && X2V_BENCH_DR == 1\n'


def guard(code):
    return IF + code + '\n#endif\n'


def insert(code, tag, inject, before=False):
    check(code.count(tag)==1,'anchor ambiguous: '+tag)
    return code.replace(tag,(inject+tag if before else tag+inject))


def patch(src, fps):
    check(h(src.encode())==PINS[fps],'unexpected resident source')
    code=insert(src,'static void on_raw(void *frame)\n',
                guard(f'#define DR_FPS {fps}\n#define DR_MODE {18 if fps==30 else 17}\n#include "dr_record.inc"'),
                True)
    code=insert(code,'    arm_oem_dpc_clip();\n',guard('    dr_on_start();'))
    # The source is read-only until unmap. The existing OB calculation already
    # finished; no pre-processing, band/DPC or codec work has touched it.
    tag='        float black=x2v_fused_black(&fused_pre_ops,&pre,src,histogram_packet);\n'
    code=insert(code,tag,guard('''        dr_record_frame(&dr_clip,frame,src,X2V_BYTES,X2V_WIDTH,X2V_HEIGHT,X2V_STRIDE,
                        atomic_load(&S.clip),u32(frame,0xb4),u64(frame,0x30),black,pre.white);'''))
    head,tail=code.split('static void end_clip(unsigned seq)\n')
    tail=insert(tail,'    finish_clip(j, n, written, atomic_load(&S.dropped), secs, e);\n',
                guard('    dr_on_end(written,e);'),True)
    code=head+'static void end_clip(unsigned seq)\n'+tail
    check(code.index('duss_hal_mem_sync_ext(handle, 1, 0, X2V_BYTES)') < code.index(tag)
          < code.index('dr_record_frame(') < code.index('        preprocess(src,')
          < code.index('        oem_dpc_encode(') < code.index('if (mapped) { int e = duss_hal_mem_unmap(handle)'),
          'source lifetime changed')
    return code


def includes(fps):
    base=Q/BUILDS[fps]/str(fps)
    receipt=json.loads((base/'receipt.json').read_text())
    runtime=json.loads((ROOT/'releases/x2v-20261213b-drive/manifest.json').read_text())['runtime']
    original=base/Path(receipt['output']).name
    check(h(original.read_bytes())==receipt['sha256']==runtime[f'/system/lib64/libx2v_quality{fps}_20261212b.so']
          and receipt['candidate_source_sha256']==PINS[fps], '13b quality runtime/source drift')
    args=receipt['commands'][0]
    check(args[4:4+len(BASE+DEFS)]==BASE+DEFS and args[-4]=='-c','build context')
    tail=args[4+len(BASE+DEFS):-4]
    check(len(tail)%2==0,'includes')
    result=[]
    for tag,path in zip(tail[::2],tail[1::2]):
        p=Path(path).resolve()
        check(tag in ['-I','-include'] and HERE.parent in p.parents and p.exists()
              and (tag=='-I' or p.name=='android_errno.h'), 'unexpected include path')
        result.extend([tag,str(p)])
    return result


def build():
    dst=OUT/'record-probe'
    dst.mkdir(parents=True,exist_ok=True)
    os.environ['TMPDIR']=str(OUT)
    for name in ['ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR']:
        os.environ[name]=str(OUT/name.lower())
    cc=[sys.executable,'-m','ziglang','cc',*BASE]
    for name in ['metadata_sample','metadata_binding']:
        subprocess.run([*cc,'-include',HERE.parent/'source-receiver-adapter/android_errno.h',
                        '-c',XMD/(name+'.c'),'-o',dst/(name+'.o')],check=True)
    report={}
    for fps in PINS:
        base=Q/BUILDS[fps]/str(fps)
        folder=dst/str(fps)
        folder.mkdir(exist_ok=True)
        src=base/'resident.c'
        code=patch(src.read_text(),fps)
        target=folder/'resident.c'
        target.write_text(code)
        flags=[*cc,*DEFS,'-I',HERE,'-I',XMD,'-I',base,*includes(fps)]
        def compile_one(source,name,opts=()):
            obj=folder/(name+'.o')
            subprocess.run([*flags,*opts,'-c',source,'-o',obj],check=True)
            return obj.read_bytes()
        # Use the same source basename and compile flags for the disabled proof.
        old=compile_one(src,'old')
        disabled=compile_one(target,'disabled')
        check(disabled==old,'probe off must be byte-identical')
        enabled=compile_one(target,'enabled',['-DX2V_BENCH_DR=1'])
        check(b'X2V_DR ' in enabled and b'xmd_sample_pinned_frame' in enabled and b'X2V_DR ' not in old,
              'arm/disarm mismatch')
        report[fps]=dict(base=h(old),source=PINS[fps],probe_source=h(target.read_bytes()),
                         probe=h(enabled),disabled_equal=True,camera_test=False,linked=False)
        print(fps,'arm64 objects ok; disabled byte-identical; enabled diagnostic path present')
    (dst/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    build()
