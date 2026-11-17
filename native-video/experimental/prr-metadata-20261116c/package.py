"""Additive metadata release based on accepted 16b; old runtime remains the fallback."""
from pathlib import Path
import datetime,hashlib,json,shutil,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
OLD=ROOT/'releases/x2v-20261116b';NEW=ROOT/'releases/x2v-20261116c'
assert not NEW.exists()
shutil.copytree(OLD,NEW)
d=json.loads((OLD/'receipt.json').read_text());entries={x['dest']:dict(x) for x in d['files']};changed=[]
def add(dest,content):
    p=NEW/'files'/dest.lstrip('/');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content)
    entries[dest]=dict(dest=dest,bytes=len(content),sha256=hashlib.sha256(content).hexdigest());changed.append(dest)
    return entries[dest]['sha256']
old_session=d['session'];old_super=d['supervisor'];old_boot=d['boot']
session='/system/etc/x2v/x2v_video_session_20261116c.sh'
supervisor='/system/etc/x2v/x2v_video_supervisor_20261116c.sh'
boot='/system/etc/x2v/x2v_product_boot_20261116c.sh'
mapping={old_session:session,old_super:supervisor,old_boot:boot}
s=(OLD/'files'/old_session.lstrip('/')).read_text()
for rate in (24,25,30):
    old=('/system/lib64/libx2v_vot24_aecache_20261113c.so' if rate==24 else f'/system/lib64/libx2v_vot{rate}_20261113g.so')
    new=f'/system/lib64/libx2v_vot{rate}_meta_20261116c.so'
    digest=add(new,(HERE/str(rate)/Path(new).name).read_bytes())
    assert s.count(old)==1 and s.count(entries[old]['sha256'])==1
    s=s.replace(old,new).replace(entries[old]['sha256'],digest);mapping[old]=new
old_guard='/system/lib64/libx2v_mfguard_meter_20261116b.so';guard='/system/lib64/libx2v_mfguard_meta_20261116c.so'
digest=add(guard,(HERE/Path(guard).name).read_bytes());mapping[old_guard]=guard
assert s.count(old_guard)==1 and s.count(entries[old_guard]['sha256'])==1
s=s.replace(old_guard,guard).replace(entries[old_guard]['sha256'],digest);add(session,s.encode())
s=(OLD/'files'/old_super.lstrip('/')).read_text();assert s.count(Path(old_session).name)==1
add(supervisor,s.replace(Path(old_session).name,Path(session).name).encode())
s=(OLD/'files'/old_boot.lstrip('/')).read_text();assert s.count(old_super)==1
add(boot,s.replace(old_super,supervisor).encode())
d.update(version='20261116c',base_release='20261116b',built_at=datetime.datetime.now().astimezone().isoformat(),
    boot=boot,session=session,supervisor=supervisor,files=list(entries.values()),changed_payload=changed,
    required_runtime=[mapping.get(p,p) for p in d['required_runtime']],installed=False,
    cold_boot_verified=False,publication_ready=False,
    metadata_change='Native exposure index, CCT, calibrated WB curve; native video ISO and native Tint in separate custom fields.',
    GUI_unchanged_from='20261116b',gui_changes=[],color_match_verified=False,
    independent_RAW_Tint_implemented=False,latest_device_validation='pending')
d['retained_fallback_boots'].insert(0,old_boot)
for key in ('cold_boot_evidence','current_device_state','installation_evidence','installed_boot','system_read_only_after_install',
            'exposure_ui_evidence','tested_temporary_supervisor_sha256','bounded_session_sha256'):
    d.pop(key,None)
(NEW/'receipt.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
shutil.copytree(HERE,NEW/'metadata-source',ignore=shutil.ignore_patterns('__pycache__','*.o','*.so'))
(NEW/'README.md').write_text('''# X2V 20261116c

在已验收的 16b 上加入 ProRes RAW 原生 ISO、色温与11点白平衡标定曲线。
保存原厂 RGB 白平衡比例，并以独立字段保存原生视频 ISO 和机内 Tint。
24fps 保留 AB 与原生被动曝光缓存，25/30fps 保留 G 管线。
跟踪、传感器模式、ISP 校正、RAW 像素处理和界面布局不变。
独立 RAW Tint 控件及机背/后期完整颜色匹配尚未完成；此前说明的限制保留。
安装、短录和重启情况以 receipt.json 及关联实机记录为准。
旧 16b 启动项保留作为回退，不覆盖原厂固件分区。
''',encoding='utf-8')
for path in (session,supervisor,boot):subprocess.run(['sh','-n',str(NEW/'files'/path.lstrip('/'))],check=True)
assert all((NEW/'files'/p.lstrip('/')).exists() for p in d['required_runtime'])
print(json.dumps(dict(release=str(NEW),changed_payload=changed),ensure_ascii=False))
