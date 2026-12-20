"""Offline source, ELF and pair-module audit; no writes except named evidence."""
import json
import sys
import tempfile
import tarfile
from pathlib import Path
from build import D2,OUT,HERE,ROOT,LOCAL,EXP,RELEASE,ROLL,abi,js,sha,verify_reference
from derive import LIVE,core
from attach import attach
from elftools.elf.elffile import ELFFile


def packaged(path):
    manifest=js(path.with_name('manifest.json'))
    ver=manifest['version']
    assert sha(path)==manifest['sha256']
    with tarfile.open(path) as t:
        rates={}
        for fps in (24,25,30,50):
            key=f'/system/lib64/libx2v_quality{fps}_{ver}.so'
            import hashlib
            actual=hashlib.sha256(t.extractfile('payload'+key).read()).hexdigest()
            assert actual==manifest['files'][key]
            rates[fps]=actual
    return dict(version=ver,rates=rates,sha=manifest['sha256'])


def verify():
    folder=RELEASE/'20261216c7/release'
    c7=packaged(folder/js(folder/'manifest.json')['package'])
    d2=packaged(D2)
    inputs=[LIVE/'livewatch.c',LIVE/'handoff.h',ROLL/'x2v_rolloff.h',
            EXP/'dr-curve-20261214/display_shoulder.h']
    inputs+=sorted(HERE.glob('*.inc'))+[HERE/'attach.py',HERE/'derive.py',HERE/'build.py']
    report=dict(scope='ELF and source checks on host only',c7=c7,d2=d2,variants={},
                inputs={str(s.relative_to(ROOT)):sha(s) for s in inputs})
    system=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64'
    imports=set()
    for lib in ('libc.so','libm.so'):
        with (system/lib).open('rb') as f:
            imports.update(s.name for s in ELFFile(f).get_section_by_name('.dynsym').iter_symbols()
                           if s['st_shndx']!='SHN_UNDEF')
    for fps in (24,25,30):
        reference=RELEASE/'receivers'/str(fps)/f'quality{fps}.so'
        assert d2['rates'][fps]==c7['rates'][fps]==sha(reference)
        verify_reference(reference,OUT/f'r{fps}'/reference.name)
        # V3 is a separate 24p-only experiment. Preserve V2 receipts.
        for label,step in ([('fast',2)] if fps==24 else []):
            dest=OUT/'v3'/label/str(fps)
            expected=js(dest/'build.json')
            assert expected['monitor_inputs']=={p.name:sha(p)for p in HERE.glob('*.inc')}
            assert expected['rolloff']==sha(ROLL/'x2v_rolloff.h')
            assert all(sha(dest/k)==v for k,v in expected['files'].items())
            assert attach((reference.parent/'resident.c').read_text(),fps,step)==(dest/'resident.c').read_text()
            with tempfile.TemporaryDirectory(dir=OUT) as td:
                core(Path(td))
                for k in ('sample.inc','patches.inc'):
                    assert sha(Path(td)/k)==sha(dest/k)
            before=abi(reference)
            after=abi(dest/reference.name)
            added=after[2]-before[2]
            assert before[:2]==after[:2] and added<=imports
            report['variants'][f'{label}{fps}']=dict(sha256=sha(dest/reference.name),
                additional_verified_imports=sorted(added),unchanged_needed=before[0],step=step)
    return report


if __name__=='__main__':
    result=verify()
    if len(sys.argv)>1:
        p=OUT/sys.argv[1]
        assert p.parent==OUT and p.suffix=='.json' and not p.exists()
        p.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print('PASS C7 = D2 daily receivers; reference object identical and ELF identical except LLD path and path hash. V3 24p source overlay and added imports verified.')
