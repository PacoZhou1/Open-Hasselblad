"""Offline check of actual C6 payload, its pinned stream files and archival first-frame logs."""
from pathlib import Path
import hashlib
import json
import re
import struct
import tarfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[5]
LOCAL=ROOT/'local-verification'
R=LOCAL/'recovery-20261216'
OUT=R/'audit-af/dr-sensor/livewatch'
C6=R/'20261216c6/release'
FILES=ROOT/'releases/x2v-20261116c/files'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def description(conf):
    conf=re.sub(r'\\\n[ \t]*','',conf)
    groups=dict(re.findall(r'^\[([^]]+)\]([\s\S]*?)(?=^\[|\Z)',conf,re.M))
    fields={k:dict(re.findall(r'^[ \t]*(\w+)\s*=\s*([^\n]+)',v,re.M)) for k,v in groups.items()}
    return fields


def ports(config):
    return {k:dict(format=v.get('format'),size=v.get('res')) for k,v in config.items()
            if v.get('physical_port')=='EAGLE2_PORT_SOUT1'}


def payload(release=C6):
    manifest=json.loads((release/'manifest.json').read_text())
    assert sha((release/manifest['package']).read_bytes())==manifest['sha256']
    with tarfile.open(release/manifest['package']) as f:
        files={n[len('payload'):]:f.extractfile(n).read() for n in f.getnames()
               if f.getmember(n).isfile() and n.startswith('payload/')}
    session,=[data.decode() for path,data in files.items() if path.endswith('/session.sh')]
    assert 'VIEW=isp' in session and 'export X2V_ISP_VIEW=1' in session
    records={}
    for fps in (24,25,30,50):
        blocks=re.findall(r'^ '+str(fps)+r'\)([\s\S]*?)^\s*;;',session,re.M)
        block=blocks[-1]
        paths=dict(re.findall(r'^\s*(LIB|LIB_SHA|SP|SP_SHA|CONF|CONF_SHA)=(\S+)',block,re.M))
        def get(which):
            key=paths[which]
            b=files[key] if key in files else (FILES/key.lstrip('/')).read_bytes()
            assert sha(b)==paths[which+'_SHA']
            return b
        lib,conf,sp=[get(k) for k in ('LIB','CONF','SP')]
        config=description(conf.decode())
        group='normal_liveview_raw_calib:'
        base=config[group+'basic']
        tpl,=[t for t in json.loads(sp)['stream_profile']['stream_groups'] if t['id']==base['template_id']]
        feed={v['id']:[x['filter_id'] for x in v['sink_filters']] for v in tpl['streams']}
        assert feed==dict(liveview=['vot_copy','color_null'],liveview_raw=['disp_null'],liveview_ml=['vot_dsh'])
        filters=config[group+'filter']
        assert 'rec=bt709l' in filters['color_null']
        assert '3dlut=lcd,0,709' in filters['color_null']
        assert filters['disp_null']=='name=null;'
        streams={}
        for name in feed:
            row=config[group+name]
            streams[name]={k:row.get(k) for k in ['res','fps','format','physical_port','buffer_nr','metadata_tag']}
            assert row['metadata_tag']=='all_common_metadata'
            rate=fps if name=='liveview_raw' or fps!=50 else 25
            assert row['fps']=='DCAM_FPS_'+str(rate*100)
        assert streams['liveview_raw']['format']=='DUSS_PIXFMT_RAW16_OPAQUE'
        assert streams['liveview']['format']=='DUSS_PIXFMT_YUV8_SP420_YUV'
        tags=config['metadata_tag']['all_common_metadata']
        assert 'GAIN_MAP' not in tags and 'HDR' not in tags
        records[fps]=dict(hashes=dict(lib=sha(lib),conf=sha(conf),sp=sha(sp)),streams=streams)
    return dict(package_sha256=manifest['sha256'],profiles=records,sinks=feed,display=filters['color_null'],
                supplied_streams=list(feed),metadata_tag_count=len(tags.split(',')),hdr_or_gainmap_tag=False)


def stock():
    cfg=next((ROOT/'resources/extracted').glob('X2DII_100C_v1_3_16_2*/system/etc/imx861bqr_hb722.conf'))
    f=description(cfg.read_text())
    return dict(sha256=sha(cfg.read_bytes()),sout1=ports(f),
                gainmap_groups=sorted({k.split(':')[0] for k in f if "gain_map" in k}),
                yuv10_groups=sorted({k.split(':')[0] for k,row in f.items() if 'YUV10' in row.get('format','')}))


def first_frames():
    folders=[LOCAL/'video-standby-usb-noise-20261209',LOCAL/'video-tools-20261110',
             ROOT/'native-video/outputs/source-isolated-221042',LOCAL/'shutter-20261213']
    paths=set()
    for root in folders:
        for pat in ['native-*.log','native-vot-logcat.txt','device-native-*.log','cam.log']:
            paths.update(root.rglob(pat))
    rx=re.compile(r'(\d\d-\d\d) (\d\d):(\d\d):(\d\d)\.(\d{3})\s+(\d+)\s+(\d+)\s+.*?BaseStreamConsumer: \(imx861bqr_sensor-(liveview(?:_raw)?)\) first_frame on_frame_buffer, frame id (\d+), width:(\d+), height:(\d+)')
    events={}
    for p in sorted(paths):
        if p.stat().st_size>60*1024**2:continue
        with p.open('r',errors='ignore') as f:
            for k,line in enumerate(f,1):
                if 'first_frame on_frame_buffer' not in line: continue
                match=rx.search(line)
                if not match:continue
                day,hour,minute,second,ms,pid,tid,port,frame,w,h=match.groups()
                if (w,h)!=(('1300','970') if port=='liveview' else ('3920','2946')):continue
                t=int(ms)+1000*(int(second)+60*(int(minute)+60*int(hour)))
                events.setdefault((day,int(pid),port,int(frame),t,int(tid)),[str(p.relative_to(ROOT)),k])
    found=[]
    for a in events:
        if a[2]!='liveview_raw': continue
        matching=[b for b in events if b[:2]==a[:2] and b[2]=='liveview' and abs(a[4]-b[4])<150]
        if len(matching)!=1: continue
        b,=matching
        found.append(dict(day=a[0],pid=a[1],raw=a[3],colour=b[3],raw_minus_colour_ms=a[4]-b[4],
                          tid_equal=a[5]==b[5],raw_log=events[a],colour_log=events[b]))
    return dict(raw_first_distinct=sum(k[2]=='liveview_raw' for k in events),nearby=found)

def descriptors():
    found=[]
    for p in sorted((LOCAL/'preview-debug-20261015/paired-live').glob('*/pair.desc')):
        info=json.loads((p.parent/'pair.json').read_text())
        b=p.read_bytes()
        u=lambda idx:struct.unpack_from('<I',b,idx)[0]
        assert (u(0x28),u(0x38),u(0x3c),u(0x40),u(0xb0))==(2,1300,970,1536,2)
        assert u(0x50)==u(0x60)==1536*970 and u(0x6c)==1536*485
        assert (p.parent/'pair_pre.nv12').stat().st_size==2234880
        assert info['same_callback'] and not info['hardware_frame_id_verified']
        found.append(dict(callback=info['callback_ordinal'],candidate_id=u(0xb4),
                          candidate_source_us=struct.unpack_from('<Q',b,0x30)[0]))
    assert len(found)==3
    return found


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    base,later=payload(),payload(R/'20261216c7/release')
    assert all(base['profiles'][n]==later['profiles'][n] for n in [24,25,30])
    import copy
    c7=copy.deepcopy(later['profiles'][50])
    assert c7['streams']['liveview_raw']['buffer_nr']=='8'
    c7['streams']['liveview_raw']['buffer_nr']='5'
    c7['hashes']['conf']=base['profiles'][50]['hashes']['conf']
    assert c7==base['profiles'][50]
    result=dict(scope='C6 local tar + hashes, 1.3.16.2 stock descriptors and archival camera logs. '
        'First-frame proximity is a hint only, not end-to-end exposure or matching timestamps.',
        payload=base,c7_package=later['package_sha256'],c7_50=later['profiles'][50],stock=stock(),
        observations=first_frames(),colour_descriptors=descriptors())
    (OUT/'evidence.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['observations'],indent=2))
