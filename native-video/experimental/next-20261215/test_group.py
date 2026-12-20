from auto6_group import *
from simulate_six import *
from unittest.mock import patch
def run():
    work={}
    with tempfile.TemporaryDirectory()as td:
        d=Path(td)
        media=d/'100HASBL';media.mkdir()
        prior=media/'B0000780.3FR'
        prior.write_bytes(b'old')
        old=scan(media)
        source=next((m.ROOT/'native-video/outputs/highres-source-20261011').glob('*/*.3FR'))
        with source.open('rb') as raw:header=raw.read(32768)
        frames=list(build_inputs(d,tile(),-1))
        photos=[media/f'B{i:07d}.3FR' for i in range(781,787)]
        for i in (5,3,1,2,0,4):
            with frames[i].open('r+b')as f:
                f.write(header);f.truncate(210510336+32768)
            frames[i].rename(photos[i])
        snap=scan(media)
        assert fresh(old,snap,scan(media))==photos
        work['arrival_disorder']='sorted then optical check'
        def fail(name,fn,text):
            try:fn()
            except ValueError as e:
                assert text in str(e),(name,e)
                work[name]=str(e)
            else:raise AssertionError(name)
        def bad(name,text):
            now=scan(media)
            fail(name,lambda:fresh(old,now,scan(media)),text)
        photos[0].rename(d/'gone')
        bad('only five','six new')
        fail('partial scan',lambda:fresh(old,snap,scan(media)),'unsettled')
        (d/'gone').rename(photos[0])
        extra=media/'B0000800.3FR'
        photos[1].rename(extra)
        bad('unrelated','numbering gap')
        extra.rename(photos[1])
        photos[0].rename(d/'gone')
        os.link(photos[1],photos[0])
        bad('hard link','duplicate input')
        photos[0].unlink()
        (d/'gone').rename(photos[0])
        snap=scan(media)
        new=d/'candidate.dng'
        validate=m.check_file
        def intervene(path,spec):
            validate(path,spec)
            extra.write_bytes(b'new')
        with patch.object(m,'check_file',side_effect=intervene):
            fail('7th file at publication',lambda:assemble(old,snap,new),'group changed')
            assert not new.exists() and not list(d.glob('.x2v-six-*'))
        extra.unlink()
        result=assemble(old,snap,new)
        assert result['checks']['dx']==-1 and result['checks']['eligible']
        assert new.exists() and scan(media)==snap
        work['full_output']=result['bytes']
        prior.write_bytes(b'old modified')
        bad('altered old file','existing images changed')
        media.rename(d/'other');media.mkdir()
        bad('changed directory','unsettled')
    print(work)
    (OUT/'groups.json').write_text(json.dumps(work,indent=2)+'\n')
if __name__=='__main__':run()
