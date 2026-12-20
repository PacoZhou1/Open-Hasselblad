"""Build temporary QA tools only. The existing 14h launch path stays authoritative."""
from pathlib import Path
import tarfile,hashlib,json,subprocess,io
ROOT=Path(__file__).resolve().parents[3]
B=ROOT/'local-verification/remaining-20261214'
W=B/'trial-j'
J=B/'20261214j'
H=ROOT/'local-verification/af-drive-20261214/20261214h'
M=json.loads((J/'manifest.json').read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def single(s,k,new):
    if s.count(k)!=1:raise ValueError(k)
    return s.replace(k,new)
def hashes(d):return ''.join(f'{v}  {k}\n' for k,v in sorted(d.items()))
def prepare():
    assert M['version']=='20261214j' and M['parent']=='20261214h'
    assert M['installed']==M['boot_entry']==False
    assert not (W/'staged').exists()
    src=J/M['package'];assert sha(src.read_bytes())==M['sha256']
    assert M['sha256']=='1fdd5434b9c2a3c8b1fc34490cc4ec56cc72e8eb1fff8ece3f58af2d98180c36'
    libs=[k for k in M['files'] if k.startswith('/system/')]
    assert len(libs)==4 and all(k.startswith('/system/lib64/libx2v_') and k.endswith('_20261214j.so') for k in libs)
    stage=(H/'activate.sh').read_text()
    stage=stage[:stage.index('\npublish)')]+'\n*) fail invalid_action;;\n'+stage[stage.index('esac\nfor dest in $files;'):]
    stage=stage.replace('20261214h','20261214j').replace('20261213b','20261214h')
    stage=single(stage,'reserve $files "$STUB" "$BOOT"','reserve $files')
    stage=single(stage,'for dst in /system/lib64/libx2v_gui_motion_20261214j.so;do','for dst in '+' '.join(libs)+';do')
    stage=single(stage,'    reserve $files','    [ -n "$files" ] || fail already_staged\n    reserve $files')
    stage='\n'.join(t for t in stage.splitlines() if not t.startswith(('STUB=','BOOT=','if [ "$1" = publish ]')))+'\n'
    assert 'publish' not in stage.split('\n',2)[2] and 'product_boot_20261214j' not in stage
    stage=single(stage,'current_photo\nhealth\n','current_photo\nhealth\n[ ! -e '+M['body_map']['path']+' ] || fail unexpected_map\n')
    switch=(H/'qa_release.sh').read_text().replace('20261214h','20261214j').replace('20261213b','20261214h')
    switch=single(switch,'cd "$D"\ncase','cd "$D"\nsha256sum -c /blackbox/x2v-shutter-20261214h/runtime.sha >/dev/null\ncase')
    switch=single(switch,'restore) player=x2v_prr_play_20261212b; next="$Q"; want="$Q"; alt="$STUB";;',
        'restore) player=x2v_prr_play_20261212b; next="$Q"; want="$Q"; alt="$Q";;')
    payload={'payload'+k:v for k,v in M['files'].items()}
    tools={'stage.sh':stage,'qa_release.sh':switch,'launch.sh':(H/'launch.sh').read_text().replace('20261214h','20261214j'),
        'preflight.sh':(H/'preflight.sh').read_text(),'series.sh':(B/'series.sh').read_text(),
        'runtime.sha':hashes({**M['files'],**M['inherited']}),'payload.sha':hashes(payload)}
    tools['tools.sha']=hashes({k:sha(b.encode()) for k,b in tools.items()})
    with tarfile.open(src) as a,tarfile.open(W/'transfer.tar','w',format=tarfile.USTAR_FORMAT) as out:
        for f in a:
            b=a.extractfile(f).read()
            assert sha(b)==payload[f.name]
            out.addfile(f,io.BytesIO(b))
        for key,text in tools.items():
            (W/key).write_text(text)
            if key.endswith('.sh'):subprocess.run(['sh','-n',W/key],check=True)
            f=tarfile.TarInfo(key);b=text.encode();f.size=len(b);f.mode=0o755 if key.endswith('.sh') else 0o644
            out.addfile(f,io.BytesIO(b))
    print(sha((W/'transfer.tar').read_bytes()))
if __name__=='__main__':prepare()
