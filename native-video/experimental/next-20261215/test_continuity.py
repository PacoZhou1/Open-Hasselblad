"""Known receipts + damaged indices + a 30-minute, 90k-frame table (no camera)."""
from continuity import *
from tempfile import TemporaryDirectory
import shutil

base=ROOT/'local-verification'
OUT=base/'next-20261215'
boot=base/'boot-20261215/20261215z6/acceptance'
trial=base/'remaining-20261214/trial-j'
profiles=[boot/str(f) for f in (24,25,30)] + [base/'recording-incident-20261215/r-human']
good=profiles+[trial/g for g in ('g3mf2','g3stretch','g3afplain')]
def rejects(fn,want):
    try: fn()
    except ValueError as e:
        assert want in str(e), (want,str(e))
        return str(e)
    raise AssertionError('accepted '+want)

def build_table(n=90000):
    def words(*values):return struct.pack('>'+len(values)*'I',*values)
    def box(s,b):return words(8+len(b))+s+b
    hdr=words(0,0,0,50000,1000*n,0)
    sample_size=3_000_012
    ss=box(b'stsz',words(0,0,n)+words(sample_size)*n)
    off=box(b'co64',words(0,n)+(32+np.arange(n)*sample_size).astype('>u8').tobytes())
    desc=box(b'stsd',words(0,1)+box(b'aprn',bytes(24)+struct.pack('>HH',3888,2912)))
    sc=box(b'stsc',words(0,1,1,1,1))
    table=box(b'stbl',desc+ss+off+sc+box(b'stts',words(0,1,n,1000)))
    root=box(b'moov',box(b'mvhd',hdr)+box(b'trak',box(b'mdia',box(b'mdhd',hdr)+box(b'minf',table))))
    return root,(32+n*sample_size+len(root),n,50,n*sample_size)

def verify():
    result=dict(pass_receipts={p.name:audit(p) for p in good},refused={},negative={})
    assert result['pass_receipts']['r-human']['not_detailed']==22
    for p in profiles[:3]:
        r=result['pass_receipts'][p.name]
        assert r['full_detail'] and r['high_iso_all'] and r['afc_human_bookends']
    for tag,delta in [('g3aflong',7),('g3day',34)]:
        result['refused'][tag]=rejects(lambda:audit(trial/tag),f'callback gaps={delta}, rejected=1')
    video,limits=build_table()
    assert movie(video,*limits)==len(video)
    result['synthetic_30min_50p_moov']=len(video)
    bad=result['negative']
    bad['short tail']=rejects(lambda:movie(video[-131072:],*limits),'incomplete moov')
    for tag,offset,reason in [(b'mdhd',20,'duration mismatch'),(b'mvhd',16,'cadence'),
            (b'stsc',16,'chunk mapping'),(b'stsd',8,'wrong codec'),(b'stsz',16,'sample holes'),
            (b'co64',24,'sample holes'),(b'stts',12,'time runs'),(b'minf',-4,'bad atom')]:
        b=bytearray(video)
        b[b.index(tag)+offset]^=1
        bad[tag.decode()]=rejects(lambda:movie(b,*limits),reason)
    with TemporaryDirectory() as t:
        temp=Path(t)
        for name in ['meta.json','saved','frames.jsonl','quality','size','tail','clip','focus','end']:
            shutil.copyfile(boot/'30'/name,temp/name)
        def corrupt(name,edit,msg):
            p=temp/name
            orig=p.read_text()
            p.write_text(edit(orig))
            bad[msg]=rejects(lambda:audit(temp),msg)
            p.write_text(orig)
        def frame(text,key,value):
            seq=text.splitlines()
            r=json.loads(seq[7])
            r[key]=value
            seq[7]=json.dumps(r)
            return '\n'.join(seq)
        corrupt('frames.jsonl',lambda s:frame(s,'commit',0),'trace order')
        corrupt('frames.jsonl',lambda s:frame(s,'source_us',1),'source cadence')
        corrupt('frames.jsonl',lambda s:frame(s,'native_id',90000),'callback gaps')
        corrupt('saved',lambda s:json.dumps(dict(json.loads(s),last_clip='another')),'wrong clip')
        corrupt('quality',lambda s:s.replace('active=660 bypass=0','active=659 bypass=1'),'incomplete filter')
        corrupt('quality',lambda s:s+s,'single matched')
        corrupt('quality',lambda s:s.replace('breaks=0','breaks=1'),'discontinuous aggregate')
    (OUT/'continuity.json').write_text(json.dumps(result,indent=2)+'\n')
    print(len(good),'reference receipts, 2 known failures,',len(bad),'negative cases')
if __name__=='__main__':verify()
