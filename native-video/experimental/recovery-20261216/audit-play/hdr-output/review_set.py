"""Read back the nine staged files and verify their identity before GL comparison."""
from samples import OUT,SRC,LOCAL,Renderer,frames,pb
from verify import reference,view,compare
from afternoon import digest
from pathlib import Path
import json,tempfile
import numpy as np

def inspect(dst):
    doc=json.loads((dst/'manifest.json').read_text())
    assert len(doc['frames'])==9 and doc['binary_sha256']==pb.sha(OUT/'frame')
    rows=[]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        d=Path(tmp);r=Renderer(d,src=SRC)
        gl=pb.Host(d)
        luts,_=pb.read_luts()
        try:
            for name in ('174240','172827','144643'):
                source=LOCAL/'recovery-20261216/afternoon'/name
                picks=[j for j in doc['frames']if j['sourceTime']==name]
                indices=[j['frameIndex'] for j in picks]
                assert len(picks)==3
                for k,(index,raw,p) in enumerate(frames(source/'subset.mov',indices)):
                    row=picks[k];info=row['diagnostics']
                    assert digest(raw.tobytes())==row['rawSHA256'] and info['frameIndex']==index
                    assert all(pb.sha(source/file)==sha for file,sha in row['sourceFilesSHA256'].items())
                    assert all(pb.sha(dst/file)==sha for file,sha in row['outputSHA256'].items())
                    h=b'P6\n972 728\n255\n';images={'info':info}
                    for field in ('base','gain','sdr'):
                        b=(dst/info[field]).read_bytes()
                        assert b.startswith(h)
                        images[field]=np.frombuffer(b[len(h):],'u1').reshape(728,972,3)
                    words=np.fromfile(dst/info['hlg'],'<u4').reshape(728,972)
                    assert np.all(words>>30==3)
                    images.update(word=words,hlg=np.stack([(words>>i)&1023 for i in (0,10,20)],axis=2))
                    ref=reference(r,raw,p)
                    assert compare(images,ref,2.)==row['reference']
                    data=view(gl,luts,images,ref)
                    rows.append(dict(serial=row['serial'],frameIndex=index,**data))
                    print(name,index,data['paired_reconstruction_pct_p99'],flush=True)
        finally:gl.r.finish()
    (OUT/'afternoon-gl.json').write_text(json.dumps(dict(gl=gl.meta,frames=rows,
        scope='Host GL330, mixed simulated H=2 and full-weight H=4, not a panel measurement'),indent=2)+'\n')

if __name__=='__main__':inspect(OUT/'afternoon')
