"""Run the stock photo ES arithmetic with decode replaced by a 2D RGB source.
No raw shader text is exported. This does not emulate an OES provider."""
import hashlib
import json
import tempfile
import zlib
from pathlib import Path
import numpy as np
from photo_bridge import QSB, OUT, Host, read_luts, encode, qerr, sha


def shader(path,version):
    d = zlib.decompress(path.read_bytes()[4:])
    return d[d.index(b'#version '+version):].split(b'\0')[0]


def rgb_surrogate(source):
    # All gain, colour, tone and LUT expressions stay untouched.
    lines = source.decode().splitlines()
    assert lines[0]=='#version 300 es'
    assert all(s=='#extension GL_OES_EGL_image_external:require'
               for s in lines if s.startswith('#extension'))
    body = '\n'.join(s for s in lines[1:] if not s.startswith(('#extension','precision ')))
    return ('#version 330\n'+body.replace('highp ','').replace('samplerExternalOES','sampler2D')
            .replace('texture2D(','texture(')).encode()


def main():
    oes = QSB.with_name('photo_oes_target.frag.qsb')
    reference = shader(QSB,b'330')
    assert reference == shader(oes,b'330')
    meta = dict(scope="Local Mac GL 330. For ES, sampler type and GLSL syntax adapted in memory. No OES, CSC, Qt, plane or device validation.",
                packages={p.name:sha(p) for p in (QSB,oes)},
                shared_desktop_program_sha256=hashlib.sha256(reference).hexdigest())
    luts,_ = read_luts()
    x = np.random.default_rng(216).uniform(0.,8.,(96,128,3))
    x[0,:8] = [[.18]*3,[0]*3,[1]*3,[1,0,0],[0,1,0],[0,0,1],[.33,.17,.1],[.73,.42,.26]]
    x[1] = np.linspace(0,16,128)[:,None]
    base,gain,_ = encode(x)
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        gl = Host(Path(tmp))
        def cases():
            for h in (0.,1.,2.,3.,4.):
                for lut in (None,luts['mp_pb_hdr'][1],luts['evf_pb_hdr'][2]):
                    yield gl.run(base,gain,h,lut)
            yield gl.run(base,gain,0,luts['mp_pb_hdr_thumb'][1],0)
        result = list(cases())
        gl.r.finish()
        meta['conditions'] = len(result)
        meta['samples_per_condition'] = int(np.prod(x.shape[:2]))
        meta['renderer'] = gl.meta['renderer']
        meta['es_math_max_error_code10'] = {}
        for p in (QSB,oes):
            assert gl.r.start(rgb_surrogate(shader(p,b'300 es')))
            try:
                delta = [qerr(a,b) for a,b in zip(result,cases())]
            finally:
                gl.r.finish()
            meta['es_math_max_error_code10'][p.name] = max(delta)
            assert len(delta)==16 and max(delta)<1., delta
    (OUT/'shader-parity.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(meta)


if __name__=='__main__': main()
