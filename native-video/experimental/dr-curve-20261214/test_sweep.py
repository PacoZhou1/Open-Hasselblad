"""No camera. ASan/UBSan packet lifecycle, C-to-Python ABI and a controlled sweep."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

import numpy as np

from candidate import ROOT, HERE, OUT, check, h
from batch_manifest import convert, HEADER, RECORD, audit_recording
from inspect_recording import inspect
from sweep import validate, run, N


def abi_test(dst):
    xmd=ROOT/'native-video/experimental/rx25_async_writer/candidate'
    flags=['-std=c11','-Wall','-Wextra','-Werror','-I',xmd,HERE/'test_dr.c']
    sp.run(['cc','-O1','-g','-fsanitize=address,undefined',*flags,'-o',dst/'test_dr'],check=True)
    blob=sp.check_output([dst/'test_dr'])
    check(len(blob)==8*RECORD,'C record count')
    for n in range(8):
        ts,seq,tv,iso,analog,digital,zero=HEADER.unpack_from(blob,n*RECORD)
        check(ts==1000000+41667*n and seq==90+n and abs(tv-.001)<1e-9 and
              (iso,analog,digital,zero)==(100,2000,1000,0),'C record layout')
        raw=np.frombuffer(blob,dtype='<u2',offset=n*RECORD+HEADER.size,count=N*N)
        check(raw[0]==16*n and raw[-1]==((1392+191)*3968+1864+191)*16%65536,
              'C tile identity')
    for name in ['ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR']:
        os.environ[name]=str(OUT/name.lower())
    sp.run([sys.executable,'-m','ziglang','cc','-target','aarch64-linux-gnu',
            '-O2',*flags,'-c','-o',dst/'arm64.o'],check=True)


def recording_test(dst):
    xmd=ROOT/'native-video/experimental/rx25_async_writer/candidate'
    sp.run(['cc','-O1','-g','-fsanitize=address,undefined','-std=c11','-Wall','-Wextra',
            '-Werror','-I',xmd,HERE/'test_record.c','-o',dst/'test_record'],check=True)
    result=sp.run([dst/'test_record'],cwd=dst,text=True,capture_output=True)
    check(result.returncode==0,result.stderr)
    path=result.stdout.strip()
    summary=inspect((dst/path).read_bytes())
    check(len(summary['source_phases'])==12 and summary['measured_scene_DR_EV'] is None,
          'no DR from one stationary exposure')
    report=summary['xdr1']
    check(len(list(dst.glob('*.xdr')))==1 and report['written']==20 and report['fps']==25,
          'failed runs should not leave files')
    for i,row in enumerate(report['rows']):
        check(row['mov_index']==8+i and row['seq']==108+i and row['optical_black']==4056.5
              and row['software_white']==64681 and row['black_level_dng']==[4049,4044,4044,4049]
              and row['bit_depth_status']==12, 'trailer round trip')


def synthetic(spec):
    rng=np.random.default_rng(20261214)
    test=dict(schema='x2v-dr-batch-v1',stage='source_le16_lshift4',mode=17,fps=24,
              stable_light_confirmed=True,unprocessed=True,levels=[])
    # Input response 4 U16/us, plateau 60,000 above black, dark sigma ~13.
    # Including shot noise and finite quantization gives a genuine low-SNR crossing.
    exposures=[0,1,2,4,8,16,100,500,1500,3500,6000,7800,11000,14000,15500,18000,22000,0]
    for i,t in enumerate(exposures):
        raw=bytearray()
        for n in range(8):
            seq=1+i*8+n
            m=HEADER.pack(200000+seq*41666,seq,(t if t else 10000)/1e6,100,2000,1000,0)
            x=min(60000,t*4)
            y=4056+x+rng.normal(0,np.sqrt(12**2+2*x),size=(N,N))
            pixels=(16*np.rint(np.clip(y,0,65520)/16)).astype('<u2')
            raw.extend(m)
            raw.extend(pixels.tobytes())
        path=spec.parent/f'{i:03d}.bin'
        path.write_bytes(raw)
        test['levels'].append(dict(kind='flat' if t else 'dark',batch=path.name,
                                   sha256=h(raw),f_number=4.,temperature_c=22))
    spec.write_text(json.dumps(test))
    manifest=convert(spec,spec.parent/'synthetic')
    return manifest


def negative(m):
    try:
        validate(m)
    except ValueError:
        return
    raise AssertionError('accepted mixed capture')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        folder=Path(td)
        abi_test(folder)
        recording_test(folder)
        file=synthetic(folder/'batch.json')
        m=json.loads(file.read_text())
        report=run(m,file.parent)
        for v in report['phases'].values():
            check(v['snr1_ev'] is not None and v['snr2_ev'] is not None and not v['issues'],v['issues'])
            check(63900<v['plateau_u16']<64150 and v['snr1_ev'][0]<12<v['snr1_ev'][1],
                  'expected synthetic result outside measured interval')
        for bad in ('video_iso','analog','sensor_dgain','f_number','fps','mode','exposure_us','temperature_c'):
            changed=deepcopy(m)
            changed['levels'][4]['frames'][0][bad]+=10
            negative(changed)
        lost=deepcopy(m)
        lost['levels'][1]['frames'].pop()
        negative(lost)
        dupe=deepcopy(m)
        dupe['levels'][1]['frames'][1]=dupe['levels'][1]['frames'][0]
        negative(dupe)
        dupe=deepcopy(m)
        dupe['levels'][1]['frames'][1]['sha256']=dupe['levels'][1]['frames'][0]['sha256']
        negative(dupe)
        leak=deepcopy(m)
        for end in (leak['levels'][0],leak['levels'][-1]):
            end['recording']={'rows':[{'optical_black':3930.} for _ in range(8)]}
        check(all('dark response inconsistent with optical black' in p['issues'] and p['snr1_ev'] is None
                  for p in run(leak,file.parent)['phases'].values()),'false claim: symmetric pedestal shift')
        gradient=deepcopy(m)
        for end in (gradient['levels'][0],gradient['levels'][-1]):
            for fr in end['frames']:
                f=file.parent/fr['file']
                data=np.fromfile(f,'<u2').reshape(N,N)
                data[:,:N//2]+=128
                dest=f.with_suffix('.leak')
                dest.write_bytes(data.tobytes())
                fr.update(file=dest.name,sha256=h(data.tobytes()))
        check(all('non-uniform dark field' in p['issues'] and p['snr1_ev'] is None
                  for p in run(gradient,file.parent)['phases'].values()),'false claim: dark gradient')
        short=deepcopy(m)
        short['levels']=short['levels'][:-4]+[short['levels'][-1]]
        check(all(p['snr1_ev'] is None for p in run(short,file.parent)['phases'].values()),
              'false claim: missing ceiling')
        bright=deepcopy(m)
        bright['levels']=[m['levels'][0]]+m['levels'][6:]
        check(all(p['snr1_ev'] is None for p in run(bright,file.parent)['phases'].values()),
              'false claim: missing floor')
        capped=deepcopy(m)
        raw=b'\xf0\xff'*(N*N)
        for group in capped['levels'][-3:-1]:
            for fr in group['frames']:
                (file.parent/fr['file']).write_bytes(raw)
                fr['sha256']=h(raw)
        check(all(p['plateau_u16']==65520 and p['snr1_ev'] is not None
                  for p in run(capped,file.parent)['phases'].values()),'constant white clipping')
        print('PASS ASan/UBSan, ARM64 compile, C wire bytes, recording hook, 10 rejects, synthetic 12 phases, gain drift, missing frame/floor/plateau, all-white plateau')
        (OUT/'sampler-tests.json').write_text(json.dumps(dict(
            synthetic=True,camera_measurement=False,
            results='ASan/UBSan C lifecycle and read extents; aarch64 compile only; C header round trip; mock sweep; rejection tests passed'),
            indent=2)+'\n')


if __name__=='__main__':
    main()
