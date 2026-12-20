"""Verify both screenings with AVFoundation, and check evidence/source pins."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from host import HERE, ROOT, OUT, DEC, SRC, sha


def main():
    source=ROOT/'native-video/experimental/recovery-20261216/post/verify_apple.swift'
    movies=[]
    for name,key in [('curves','files'),('film','sourceFiles'),('daylight','files')]:
        info=json.loads((OUT/(name+'.json')).read_text())
        for leaf,pin in info[key].items():
            path=next(p for p in (HERE/leaf,SRC/leaf,DEC) if p.name==leaf and p.is_file())
            assert sha(path)==pin,path
        if 'output' in info:
            path=OUT/info['output']['file']
            assert sha(path)==info['output']['sha256']
            movies.append(path)
    assert len(movies)==2
    for name,field in [('stress','sha'),('reclip','header'),('exr','green')]:
        assert json.loads((OUT/(name+'.json')).read_text())[field]==sha(HERE/'x2v_green.h')
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        exe=Path(td)/'check'
        env=dict(os.environ,TMPDIR='.',CLANG_MODULE_CACHE_PATH=td,SWIFT_MODULE_CACHE_PATH=td)
        subprocess.run(['swiftc','-suppress-warnings','-module-cache-path',td,source,'-o',exe],
                       check=True,env=env,cwd=td)
        data=subprocess.check_output([exe,*movies],env=env,cwd=td,text=True)
    assert data.count('Apple HDR: true')==data.count('360 frames, 10-bit, consecutive PTS: true')==2
    result=dict(scope='AVFoundation file decode only; no panel or Resolve render.',
                validator=sha(source),checker=sha(HERE/'readback.py'),
                files={f.name:sha(f) for f in movies},results=data.splitlines())
    (OUT/'apple.json').write_text(json.dumps(result,indent=2)+'\n')
    print(data)


if __name__=='__main__':main()
