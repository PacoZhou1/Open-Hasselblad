from switch import HERE,one
from pathlib import Path
import sys, json,hashlib
PLAY=HERE.parent/'preview-player-20261214'
sys.path.insert(0,str(PLAY))
import adapt,screen
def surface(s):
    s=adapt.surface(s)
    s=screen.gui('PrrFrameSurface.qml',s)
    # Progress and command receipts use the normal channel; fresh frames
    # use tiny local generation notifications. The GUI still decodes async.
    return one(s,'property bool localFrames:false','property bool localFrames:true')
def controls(s):
    return (HERE/'VideoPlaybackControls.qml').read_text()
def supervisor(s,player):
    s=one(s,'PLAY=/system/bin/x2v_prr_play_20261212b','PLAY='+player)
    return one(s,'--listen 127.0.0.1:18763 --dir "$PLAYDIR"','--listen 127.0.0.1:18763 --banks --compact-motion --dir "$PLAYDIR"')
def path(matched=False):
    base=HERE.parents[2]/'local-verification/recovery-20261216'/('player-detail' if matched else 'player-motion')
    info=json.loads((base/'receipt.json').read_text())
    p=base/'x2v_prr_play'
    assert hashlib.sha256(p.read_bytes()).hexdigest()==info['sha256'] and info['guard'] and info['pair']
    assert info['compact'] and b'--compact-motion' in p.read_bytes()
    assert bool(info.get('matched'))==matched
    assert b'--banks' in p.read_bytes() and b'seekable' in p.read_bytes()
    checks=json.loads((base/'checks.json').read_text())
    assert checks['source']==hashlib.sha256((base/'src/prr_play.c').read_bytes()).hexdigest()
    assert all('cleanup passed' in checks[k] for k in ('address,undefined','thread'))
    return p

def release(matched=False,still=None):
    """Relink the same objects without offline debug symbols. Do not change any loaded section."""
    from make_player import app
    from elftools.elf.elffile import ELFFile
    import subprocess
    old=path(matched) if still is None else still
    d=old.parent
    if still is not None:
        info=json.loads((d/'receipt.json').read_text())
        assert info['sha256']==hashlib.sha256(old.read_bytes()).hexdigest()
        assert info['base']==hashlib.sha256(path(True).read_bytes()).hexdigest()
        assert info['gate']=='--hdr-dir /tmp/x2v-prr-hdr'
    out=d/'release-player'
    objects=[d/(x+'.o') for x in (*app.TARGETS['x2v_prr_play'],'oem_spotmap.c')]
    if still is not None:objects.extend([d/'hdr_frame.c.o',d/'publish.c.o'])
    subprocess.run([sys.executable,'-m','ziglang','ld.lld','-m','aarch64linux','-pie','--gc-sections','--strip-all',
         '--entry=_start','--dynamic-linker=/system/bin/linker64','--version-script='+str(d/'exports.map'),
         '--export-dynamic-symbol=inotify_add_watch','--allow-shlib-undefined','-z','now','-z','relro',
         *objects,*[app.S/'lib64'/k for k in app.LIBS],'-o',out],check=True)
    def loaded(p):
        with p.open('rb')as fh:
            elf=ELFFile(fh)
            return elf.header['e_entry'],[dict(x.header) for x in elf.iter_segments()],{
                s.name:(s['sh_addr'],s['sh_size'],s['sh_flags'],hashlib.sha256(s.data()).hexdigest())
                for s in elf.iter_sections() if s['sh_flags']&2}
    assert loaded(old)==loaded(out)
    print('player: all mapped sections identical',old.stat().st_size,'->',out.stat().st_size)
    return out
