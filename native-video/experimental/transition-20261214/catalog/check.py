"""Use real files as inputs to the same AWK. Never rely on an empty scan."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess,json
here=Path(__file__).resolve().parent
def test():
    with TemporaryDirectory() as root:
        d=Path(root)
        meta=d/'.x2v-meta'
        meta.mkdir()
        def build(names,expect):
            (d/'.m').write_text(''.join(p.name+'*\n' for p in meta.iterdir()))
            (d/'.f').write_text(''.join(n+'\n' for n in names))
            p=subprocess.run(['awk','-v','base='+root,'-f',here/'flat.awk',d/'.m',d/'.f'],capture_output=True)
            assert p.returncode==expect,(names,p.returncode,p.stderr)
            if expect==0:return json.loads(p.stdout)['clips']
        raw='{"schema":1,"format":"ProRes RAW","width":3888,"height":2912,"bytes":5471234567,"duration":1.245,"error":0}\n'
        a='X2V_PRR_20261215_001045'
        b='X2V_PRR_20250919_162340'
        f,g=a+'.mov*',b+'.mov'
        one=meta/(a+'.json')
        one.write_text(raw)
        (meta/(b+'.json')).write_text(raw)
        (meta/(b+'.ppm')).touch()
        clips=build([f,g],0)
        assert [v['id'] for v in clips]==[a,b] and clips[0]['thumbnail']==''
        assert clips[1]['thumbnail']==str(meta/(b+'.ppm')) and clips[0]['bytes']==5471234567
        assert clips[0]['duration']==1.245 and clips[1]['source']==str(d/g)
        for names in ([],[f,f],[g,f],[f+'.bak'],[g+'@'],[g+'/'],['../'+g],['X2V_PRR_20250101_121201.mov'],[f,'X2V_DNG_20250918_101010/'],['X2V_H264_20240222_163625/']):
            build(names,77)
        for invalid in ('',raw*2,raw.replace('0}', '1}'),raw.replace('1.245','nan'),raw.replace('1.245','-1'),
                        raw.replace('5471234567','001'),raw.replace('3888','11656'),raw.replace('1.245','1,"duration":2')):
            one.write_text(invalid)
            build([f,g],77)
        print('Flat: full list + mixed formats, empty, missing, ambiguous, invalid, reordered accounted for')
if __name__=='__main__':test()
