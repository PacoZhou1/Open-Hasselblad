"""Check the local release contract and cross-correlate old device observations."""
import io
import json
import re
from elftools.elf.elffile import ELFFile
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtTest import QTest
from bundle import ROOT, SAVED, D2, digest, functions
from preference import wait


def symbols(data, imported):
    elf=ELFFile(io.BytesIO(data))
    assert elf.header.e_machine=='EM_AARCH64'
    return {sym.name for sym in elf.get_section_by_name('.dynsym').iter_symbols()
            if sym.name.startswith('x2v_motion_') and (sym['st_shndx']=='SHN_UNDEF')==imported}


def linked(files):
    name='/system/lib64/libx2v_motion_capture_20261117b.so'
    assert name in next(s for s in files['session.sh'].splitlines() if s.startswith('PRELOAD='))
    assert 'export X2V_MOTION_CAPTURE=NATIVE_MOTION_20261117' in files['session.sh']
    rel=ROOT/'releases/x2v-20261117b-gyro-export'
    data=(rel/('files'+name)).read_bytes()
    assert digest(data)==json.loads((rel/'receipt.json').read_bytes())['files'][name]['sha256']
    exports=symbols(data,False)
    required={'x2v_motion_'+op for op in ('begin','end','frame','recording','clock','release')}
    rates={}
    for rate in (24,25,30,50):
        lib=next(data for name,data in files.items() if name.startswith('libx2v_quality%d_'%rate))
        imports=symbols(lib,True)
        assert required<=imports<=exports,(imports,exports)
        rates[rate]=digest(lib)
    return dict(archive_dependency=name,dependency_sha256=digest(data),required=sorted(required),
                receiver_sha256=rates)


def old_samples():
    pairs={'wide':'r16-d2-wide.json','restart-30':'d2-postboot.json',
           '50-release':'50-release-20261216d2-take.json',
           '50-steady-1':'20261216d2/50-steady-1/hardware-post.json'}
    runs={}
    for name,ref in pairs.items():
        root=D2/name
        with (root/'frames.jsonl').open() as log:
            f=json.loads(next(log))
        previous=json.loads((SAVED/ref).read_bytes())
        meta=json.loads((root/'meta.json').read_bytes())
        m=previous['motion']
        assert f['pid']==m['pid'] and f['fps']==meta['fps'] and f['reserved']==meta['frames']
        enabled,disabled=f['recording_enable_before_ns'],f['recording_disable_after_ns']
        inside=enabled<=m['mono_ns']<=disabled
        assert m['native_ready'] and m['ibis_requested'] and m['ibis_native_mode']==m['ibis_run_mode']==1
        assert m['frame_overflow']==m['imu_overflow']==0
        if name=='50-steady-1':
            assert not inside and not m['recording'] and m['mono_ns']>disabled
            assert previous['state']['phase']=='saved' and previous['state']['source_pid']==m['pid']
            stock=previous['camera']
        else:
            assert inside and m['recording']
            assert {previous[k]['source_pid'] for k in ('before','start','progress','stop')}=={m['pid']}
            assert previous['stop']['frames']==meta['frames']
            stock=previous['active']
        assert 'E_IbisMode_Half(1)' in stock and 'E_AutoFocusStatus_RunningCont(3)' in stock
        runs[name]=dict(scope='during recording' if inside else 'after stop only',
                        pid=m['pid'],fps=f['fps'],frames=meta['frames'],sample_ns=m['mono_ns'],
                        recording_envelope_ns=[enabled,disabled],native_ibis=1,af='RunningCont',
                        file=ref,sha256=digest((SAVED/ref).read_bytes()))
    watches={}
    for rate in ('24','25','30'):
        folder=D2/rate
        watch=(folder/'watch').read_text()
        focus=(folder/'focus').read_text()
        with (folder/'frames.jsonl').open() as f: head=json.loads(next(f))
        assert f"WATCH_START owner={head['pid']}" in watch and 'E_AutoFocusStatus_RunningCont(3)' in focus
        assert 'E_CameraKeyOption_Override(3)' in focus and 'E_DriveModes_SlowBurst(6)' in focus
        watches[rate]=dict(owner=head['pid'],starts=watch.count(' AF_START '),focus='RunningCont')
    return dict(ibis=runs,af_watch=watches,imaging_benefit_measured=False)


def settings(files,tmp):
    main=files['main.qml']
    controls=files['ExperimentalVideoSettings.qml']
    keys=('VideoIbis','GyroExport')
    funcs=functions(main,' '.join(op+k+'Preference' for k in keys for op in ('read','set')))
    base='file:///blackbox/x2v-native-20261011/product/'
    assert funcs.count(base)==4
    f=(tmp/'video-ibis.enabled',tmp/'gyro-export.enabled')
    for path in f: path.write_text('0\n')
    funcs=funcs.replace(base,tmp.as_uri()+'/')
    lines=[line for line in controls.splitlines() if re.search(
        r'(property bool (videoIbis|gyroExport)Enabled|signal (videoIbis|gyroExport)Requested|function toggle(VideoIbis|GyroExport))',line)]
    assert len(lines)==6
    for name,cap in [('videoIbis','VideoIbis'),('gyroExport','GyroExport')]:
        token=f'on{cap}Requested: (enabled) => root.set{cap}Preference(enabled)'
        assert token in main
        lines.append('    '+token)
    scene='import QtQuick\nQtObject {\n    id:root; property bool editable:true\n'+'\n'.join(lines)+'\n'+funcs+'\n}'
    eng=QQmlEngine()
    component=QQmlComponent(eng)
    component.setData(scene.encode(),QUrl.fromLocalFile(str(tmp/'Ibis.qml')))
    if component.isError(): raise RuntimeError([str(x) for x in component.errors()])
    obj=component.create()
    def state(): return [obj.property(k) for k in ('videoIbisEnabled','gyroExportEnabled')]
    def disk(): return [int(path.read_text()) for path in f]
    results=[]
    for op,values in [('VideoIbis',[1,0]),('GyroExport',[1,1]),('VideoIbis',[0,1]),('GyroExport',[0,0]),('VideoIbis',[1,0])]:
        assert getattr(obj,'toggle'+op)()
        wait(lambda:state()==values)
        assert disk()==values
        results.append(state())
    obj.setProperty('editable',False)
    assert not obj.toggleVideoIbis() and not obj.toggleGyroExport()
    QTest.qWait(20)
    assert state()==disk()==[1,0]
    return dict(readback_ibis_and_gyro_export=results,disabled_blocked=True)
