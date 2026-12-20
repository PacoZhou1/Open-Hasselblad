"""MOV timing verification using the saved last 512KiB from the camera."""
import struct,sys,json
from pathlib import Path
def parse(d):
    a=(d/'tail').read_bytes()
    length=int((d/'size').read_text())
    meta=json.loads((d/'meta.json').read_text())
    root=a.rindex(b'moov')-4
    def nums(offset,fmt):return struct.unpack_from('>'+fmt,a,offset)
    assert root>=0 and nums(root,'I')[0]==len(a)-root
    i=a.index(b'stsz',root)
    const,n=nums(i+8,'II')
    assert not const and 0<n<1000000 and n==meta['frames']
    sizes=nums(i+16,str(n)+'I')
    i=a.index(b'co64',root)
    assert nums(i+8,'I')[0]==n
    offsets=nums(i+12,str(n)+'Q')
    assert all(offsets[j]+sizes[j]==offsets[j+1] for j in range(n-1))
    assert offsets[-1]+sizes[-1]==length-len(a)+root
    assert sum(sizes)==meta['bytes']
    i=a.index(b'stts',root)
    runs,count,step=nums(i+8,'III')
    assert runs==1 and count==n
    i=a.index(b'mdhd',root)
    ts=nums(i+(24 if a[i+4] else 16),'I')[0]
    assert meta['fps'] in (24,25,30,50) and ts==step*meta['fps']
    i=a.index(b'aprn',root)
    assert nums(i+28,'HH')==(3888,2912)
    return dict(frames=n,first=offsets[0],last=offsets[-1],fps=ts/step,duration=n*step/ts,ssize=sum(sizes))
if __name__=='__main__':
    for name in sys.argv[1:]:
        d=Path(__file__).resolve().parents[3]/'local-verification/full50-20261214'/name
        print(name,parse(d))
