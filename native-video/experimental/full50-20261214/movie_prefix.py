"""For offline diagnostics, decode only full samples from a verified partial transfer.
The source and on-camera master are never modified. No missing payload is padded.
"""
from pathlib import Path
import struct,subprocess,json,sys,tempfile,contextlib
from atoms import parse

@contextlib.contextmanager
def compact(root,limit=None):
    m=parse(root)
    name=Path((root/'clip').read_text().strip()).name
    src=root/name
    if not src.exists():src=src.with_suffix('.part')
    a=bytearray((root/'tail').read_bytes())
    del a[:a.rindex(b'moov')-4]
    count=m['frames']
    sz=a.index(b'stsz')
    co=a.index(b'co64')
    lengths=struct.unpack_from('>'+str(count)+'I',a,sz+16)
    starts=struct.unpack_from('>'+str(count)+'Q',a,co+12)
    num=sum(off+size<=src.stat().st_size for off,size in zip(starts,lengths))
    if limit:num=min(num,limit)
    # Need at least eight bytes to form the free atom after stsz.
    num=min(num,count-2)
    assert 0<num<count and starts[0]==36
    end=starts[num]
    assert num>0
    def put(i,v):struct.pack_into('>I',a,i,v)
    def size(i):return struct.unpack_from('>I',a,i)[0]
    assert size(a.index(b'stsc')+8)==1 and size(a.index(b'stsc')+16)==1
    assert not any(k in a for k in [b'ctts',b'edts',b'stss'])
    for p,width,header in ((sz,4,20),(co,8,16)):
        assert size(p-4)==header+width*count
        put(p-4,header+width*num)
        pos=p-4+header+width*num
        room=width*(count-num)
        put(pos,room)
        a[pos+4:pos+8]=b'free'
        a[pos+8:pos+room]=bytes(room-8)
        put(p+header-8,num)
    t=a.index(b'stts')
    step=size(t+16)
    put(t+12,num)
    for field in (b'mvhd',b'mdhd',b'tkhd'):
        i=a.index(field)
        assert a[i+4]==0
        duration=i+(24 if field==b'tkhd' else 20)
        assert size(duration)==step*count
        put(duration,step*num)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        dst=Path(tmp)/'prefix.mov'
        if sys.platform=='darwin' and subprocess.run(['cp','-c',src,dst],stderr=subprocess.DEVNULL).returncode==0:
            pass
        else:
            with src.open('rb') as s,dst.open('wb') as d:
                while d.tell()<end:
                    b=s.read(min(8<<20,end-d.tell()))
                    assert len(b)
                    d.write(b)
        with dst.open('r+b') as fd:
            fd.truncate(end)
            # X2V reserves 16 bytes in front of sample 0. The finalizer
            # converts wide+mdat to an extended-size mdat above 4 GiB.
            # Keep that layout and the original co64 offsets in the copy.
            fd.seek(20)
            kind=fd.read(16)
            if kind[:8]==struct.pack('>I4s',1,b'mdat'):
                if struct.unpack_from('>Q',kind,8)[0]!=m['ssize']+16:
                    raise ValueError('invalid extended mdat length')
                fd.seek(28)
                fd.write(struct.pack('>Q',end-20))
            elif kind==struct.pack('>I4sI4s',8,b'wide',m['ssize']+8,b'mdat'):
                fd.seek(28)
                fd.write(struct.pack('>I',end-28))
            else:
                raise ValueError('unrecognized X2V media header')
            for off,length in zip(starts[:num],lengths[:num]):
                fd.seek(off)
                assert fd.read(8)==struct.pack('>I4s',length,b'prrf')
            fd.seek(end)
            fd.write(a)
        yield dst,num

if __name__=='__main__':
    from verify_movie import D,dh,np
    import zlib
    p=D/sys.argv[1]
    with compact(p,int(sys.argv[2]) if len(sys.argv)>2 else None) as (v,n):
        print('Complete samples available:',n,flush=True)
        crc=set()
        with subprocess.Popen([dh.DEC,'-v','error','-xerror','-threads','4','-i',v,'-fps_mode','passthrough',
                '-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1'],stdout=subprocess.PIPE) as ff:
            for k in range(n):
                raw=ff.stdout.read(3888*2912*2)
                assert len(raw)==3888*2912*2
                crc.add(zlib.crc32(raw))
            assert not ff.stdout.read(1) and ff.wait()==0
        result={'decoded_prefix':n,'different_crc':len(crc),'clip':(p/'clip').read_text().strip()}
        print(result)
        (p/'prefix-verified.json').write_text(json.dumps(result,indent=2))
