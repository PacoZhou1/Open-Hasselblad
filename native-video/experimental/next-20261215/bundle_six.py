"""Small local Mac package; excludes private RAWs, metadata and any camera binary."""
from compile_six import *
from zipfile import ZipFile,ZIP_DEFLATED
def main():
    receipt=json.loads((OUT/'build.json').read_text())['versions']['host']
    scene=json.loads((OUT/'scene.json').read_text())
    native=json.loads((OUT/'native-report.json').read_text())
    assert native['pixels_identical']==407505420 and native['negative_green']==203752710
    assert native['binary']==receipt['sha256']
    assert scene['binary']==receipt['sha256']==sha(OUT/'auto6-host')
    assert scene['results']['0_small']['rc']==1
    paths={'auto6-host':OUT/'auto6-host','README.md':HERE/'AUTO6.md',
           'LICENSE.txt':SIX/'vendor/LICENSE.txt'}
    pkg=OUT/'X2V-Auto6-Mac-arm64.zip'
    work=pkg.with_suffix('.work')
    with ZipFile(work,'w',compression=ZIP_DEFLATED)as z:
        for name,path in paths.items():
            z.write(path,'X2V-Auto6/'+name)
    with tempfile.TemporaryDirectory()as td:
        subprocess.run(['unzip','-q',work,'-d',td],check=True)
        d=Path(td)/'X2V-Auto6'
        assert set(p.name for p in d.iterdir())==set(paths)
        assert all(sha(d/k)==sha(v) for k,v in paths.items())
        # No source supplied: only test the packaged executable after extraction.
        p=subprocess.run([d/'auto6-host'],capture_output=True)
        assert p.returncode==2 and b'--merge-rggb' in p.stderr
    work.replace(pkg)
    print(pkg.name,pkg.stat().st_size,sha(pkg))
if __name__=='__main__':main()
