"""Isolated QA player with local publication; old --dir route remains the default."""
from make_player import HERE,OUT,app,c,one,sha,os,sys,shutil,json
import check as host
from pathlib import Path

def player(s):
    s=one(s,'    int scale, threads, listen_fd,','    int banks;\n    int scale, threads, listen_fd,')
    s=one(s,'    snprintf(path, sizeof path, "%s/frame.ppm", p->dir);','''    if(p->banks)
        snprintf(path,sizeof path,"%s/bank%d.ppm",p->dir,p->generation%4);
    else
        snprintf(path, sizeof path, "%s/frame.ppm", p->dir);''')
    s=one(s,'    if (close(fd)) return -1;\n    return rename(tmp, path);',
          (HERE/'banks.inc').read_text().rstrip())
    return one(s,'        else if (!strcmp(a, "--threads") && v)',
        '''        else if (!strcmp(a,"--banks"))
            p.banks=1;
        else if (!strcmp(a, "--threads") && v)''')

def gui(k,s):
    if k=='main.qml':
        return one(s,'        id: rgbSurface\n','        id: rgbSurface\n        localFrames:root.testPrr && root.testFast\n')
    if k!='PrrFrameSurface.qml':return s
    mark='    function pollState() {'
    s=one(s,mark,(HERE/'serial.inc').read_text()+mark)
    s=one(s,'if (typeof st.generation === "number" && st.generation !== lastGeneration) {',
     'if(root.localFrames)root.drawLocal(st.generation);\n        else if (typeof st.generation === "number" && st.generation !== lastGeneration) {')
    s=one(s,'? 80 : 16','? 80 : (root.localFrames && root.lastPhase==="playing" ? 160 : 16)')
    return s

def build(name):
    assert name in ('stream','stream2','stream3','stream4')
    base=OUT.parent/'pool3'
    root=OUT.parent/name
    assert not (root/'staged').exists()
    original=json.loads((base/'receipt.json').read_text())
    assert sha(base/'x2v_prr_play')==original['sha256']
    assert original['sha256'].startswith('1a8c157bb8c1')
    assert all(sha(base/'src'/k)==v for k,v in original['sources'].items())
    src=root/'src'
    shutil.copytree(base/'src',src,dirs_exist_ok=True)
    f=src/'prr_play.c'
    f.write_text(player(f.read_text()))
    if name!='stream':
        from sample import accelerate
        accelerate(src,'stream3' if name=='stream4' else name)
    if name in ('stream3','stream4'):
        from dpc8 import adapt
        adapt(src)
    if name=='stream4':
        body=f.read_text()
        begin=body.index('struct render_job {')
        end=body.index('static void *read_fn',begin)
        assert 'v->out_h*i/n' in body[begin:end]
        f.write_text(body[:begin]+(HERE/'slice_draw.inc').read_text()+'\n'+body[end:])

    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):os.environ[k]=str(c.OUT/k.lower())
    app.P,app.B=src,root
    app.built.clear()
    flags=json.loads((c.OUT/'player/receipt.json').read_text())['flags']
    receipt=app.build('x2v_prr_play',[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c'],[],flags)
    assert receipt['exports']==original['exports'] and receipt['needed']==original['needed']
    fresh=set(receipt['imports'])-set(original['imports'])
    assert not fresh,fresh
    receipt.update(parent_sha256=original['sha256'],host_build_only=True,pair=True,cached=False)
    (root/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(name,receipt['sha256'][:16],fresh,flush=True)
    host.OUT=root;host.SRC=src
    host.probe('address,undefined')
if __name__=='__main__':build(sys.argv[1])
