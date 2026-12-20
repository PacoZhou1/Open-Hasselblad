"""Offline only. Run the local firmware QSB's own GL 330 program on the Mac.

No extracted shader, LUT or movie is stored in a deliverable. The QSB has
desktop and OES variants; running this one does not exercise OES or Wayland.
"""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = ROOT / 'local-verification/recovery-20261216/audit-hdr'
SYS = next((ROOT/'resources/extracted').glob('X2DII_100C_v1_3_16_2*/system'))
QSB = ROOT/'resources/gui-resources/0/shaders/photo.frag.qsb'
DEC = ROOT/'local-verification/false-colour-20261110/decoder/ffmpeg'
CAP = 4.
sys.path.insert(0, str(HERE.parent.parent/'full50-20261214'))
from movie_prefix import compact


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Host:
    def __init__(self, tmp):
        lib = tmp/'render.dylib'
        subprocess.run(['clang','-std=c11','-O2','-Werror','-Wall','-Wextra',
                        '-dynamiclib','-framework','OpenGL', HERE/'render.c',
                        '-o',lib],check=True,env=dict(os.environ,TMPDIR=str(tmp)))
        self.r = C.CDLL(str(lib))
        blob = QSB.read_bytes()
        source = zlib.decompress(blob[4:])
        assert len(source) == int.from_bytes(blob[:4],'big')
        shader = source[source.index(b'#version 330'):].split(b'\0')[0]
        self.r.start.restype = C.c_char_p
        self.r.start.argtypes = [C.c_char_p]
        self.r.render.argtypes = [C.c_int,C.c_int,C.c_void_p,C.c_void_p,C.c_void_p,
                                  C.c_float,C.c_float,C.c_int,C.c_int,C.c_void_p]
        self.r.finish.restype = None
        renderer = self.r.start(shader)
        assert renderer, 'OpenGL 4.1 context or GLSL 330 shader failed'
        self.meta = dict(renderer=renderer.decode(), qsb_sha256=sha(QSB),
                         gl330_sha256=hashlib.sha256(shader).hexdigest())

    def run(self,base,gain,h,lut=None,mode=1,packing=0):
        b,g = [np.ascontiguousarray(v,dtype='f4') for v in (base,gain)]
        assert b.shape == g.shape and b.ndim == 3 and b.shape[-1] == 3
        if lut is not None:
            assert lut.shape == (28,28,28,3)
            lut = np.ascontiguousarray(lut,dtype='f4')
        out = np.empty_like(b)
        if packing==8:
            b = np.rint(b*255).astype('u1')
        if packing==10:
            r,gg,bb = np.moveaxis(np.rint(b*1023).astype('u4'),-1,0)
            b = np.ascontiguousarray(r | (gg<<10) | (bb<<20) | np.uint32(3<<30))
        err = self.r.render(b.shape[1],b.shape[0],b.ctypes.data,g.ctypes.data,
                            None if lut is None else lut.ctypes.data,h,CAP,mode,packing,out.ctypes.data)
        assert err == 0 and np.isfinite(out).all(), err
        return out


def read_luts():
    data,meta = {},{}
    for side,n in (('mp',6),('evf',5)):
        for signal in ('hdr','hdr_thumb','sdr'):
            name = side+'_pb_'+signal
            p = SYS/'etc/dispalgo'/('cm_'+name+'.json')
            j = json.loads(p.read_text())
            b = p.with_suffix('.bin')
            assert j['lut_width'] == 28 and j['lut_channels'] == 3
            assert j['lut_bit_depth'] == 10 and j['lut_format'] == 'cube_r'
            assert j['param_count'] == n and len(j['param_list']) == n
            d = np.fromfile(b,'<u2').reshape(n,28,28,28,3)
            assert d.max() <= 1023
            data[name] = d.astype('f4')/1023
            meta[name] = dict(shader_input_order='R fastest; G next; B slowest',
                              levels=j['param_list'],parameter=j['param_name'],
                              sha256=sha(b),cfg_sha256=sha(p))
    return data,meta


def profile_info():
    keys = ('hdr_display_en','fixed_headroom','hdr_lv_ml','hdr_pb_ml',
            'default_ref_white','default_max_brightness','default_max_headroom')
    profiles = {}
    for p in sorted((SYS/'etc/dispalgo').glob('ab_*.json')):
        j = json.loads(p.read_text())
        profiles[p.stem] = dict(sha256=sha(p),**{k:j[k] for k in keys})
    return profiles


# The shader expects a gamma-2.2 P3 base. Construct D65 conversion matrices
# from chromaticities, independently of its P3 -> output gamut constants.
def xyz(primaries):
    c = np.array(primaries,dtype='f8')
    p = np.column_stack([c,1-c.sum(1)]).T
    white = np.array([.3127,.3290,.3583])/.3290
    return p * np.linalg.solve(p,white)


P3 = xyz([[.68,.32],[.265,.69],[.15,.06]])
UHD = xyz([[.708,.292],[.17,.797],[.131,.046]])
M = np.linalg.solve(UHD,P3)
TO_P3 = np.linalg.inv(P3)
TO_709 = np.array([[3.2404542,-1.5371385,-.4985314],
                   [-.969266,1.8760108,.041556],[.0556434,-.2040259,1.0572252]])


def mul(x,m):
    return np.einsum('...i,ji->...j',x,m,optimize=False)


def hlg(linear):
    t = np.clip(linear,0,1)
    return np.where(t < 1./12., np.sqrt(3*t),
                    .17883277*np.log(np.maximum(12*t-.28466892,.001))+.55991073)


def unhlg(code):
    return np.where(code < .5,code*code/3,
                    (np.exp((code-.55991073)/.17883277)+.28466892)/12.)


def lookup(rgb,lut):
    # The on-disk cube has x=red stride 1, y=green stride 28, z=blue stride 784.
    p = np.clip(rgb,0.,1.)*27
    lo = np.minimum(p.astype(np.int32),26)
    t = p-lo
    r,g,b = np.moveaxis(lo,-1,0)
    u,v,w = np.split(t,3,axis=-1)
    def row(z,y):
        return (1-u)*lut[z,y,r]+u*lut[z,y,r+1]
    def plane(z):
        return (1-v)*row(z,g)+v*row(z,g+1)
    return (1-w)*plane(b)+w*plane(b+1)


def encode(p3,bits=8):
    # Peak-ratio shoulder is active before quantization, including at H=0.
    # The gain map stores the residual, never baked into the original movie.
    x = np.maximum(p3,0)
    peak = np.max(x,-1,keepdims=True)
    knee = .625
    d = np.maximum(peak-knee,0)
    base_peak = knee+d/(1.+d/(1.-knee))
    ratio = np.maximum(peak,knee)/base_peak
    maxval = (1<<bits)-1
    base = np.rint(np.power(x/ratio,1/2.2)*maxval)/maxval
    log_gain = np.log2(ratio)
    map8 = np.rint(255*np.clip(log_gain/CAP,0,1))/255
    return base.astype('f4'), np.repeat(map8.astype('f4'),3,-1), log_gain[...,0] > CAP


def ref(base,gain,h):
    linear = mul(base.astype('f8')**2.2,M)
    return hlg(linear*np.exp2(gain*np.clip(h,0,CAP)-h))


def qerr(a,b):
    return round(float(np.max(np.abs(a-b))*1023),5)


def pct(a):
    return round(float(a.mean()*100.),5)


def smooth(x,a,b):
    t = np.clip((x-a)/(b-a),0,1)
    return t*t*(3-2*t)


def guard(p3,r709,q):
    """Only fade when the raw phases, brightness and RGB agree (12/14 guard)."""
    a,b,c,d = np.moveaxis(q,-1,0)
    half = (smooth(a,12288,31744)*smooth(b,29696,49152)*smooth(c,55296,64512)*
            smooth(r709.min(-1),.25,.625)*.96875)
    full = smooth(a,64512,65408)
    fade = (half+(1-half)*full)*smooth(r709.max(-1),.625,1.)*smooth(d,64512,65408)
    # Preserve the brightest channel even on a clipped neutral. Hard capping
    # the top at one would make a clipped light dimmer than its perimeter.
    peak = p3.max(-1,keepdims=True)
    t = fade[...,None]
    return p3*(1-t)+t*peak, fade


def direct_code(p3,h):
    """Unquantized target. No gain attachment; update when headroom changes."""
    x = np.maximum(p3,0)
    peak = np.maximum(x.max(-1,keepdims=True),.625)
    d = peak-.625
    ratio = peak/(.625+d/(1+d/.375))
    w = np.clip(h/CAP,0,1)
    linear = mul(x,M)/ratio * np.minimum(ratio,2**CAP)**w
    return hlg(linear/2**h)


def direct(gl,code,bits,lut):
    top = (1<<bits)-1
    b = np.rint(code*top)/top
    return gl.run(b,np.zeros_like(b),0,lut,0,packing=bits)


def quality(rendered,ideal,mask):
    error = np.max(np.abs(rendered[mask]-ideal[mask]),axis=-1)*1023
    return dict(p50=round(float(np.median(error)),4),p99=round(float(np.percentile(error,99)),4),
                maximum=round(float(error.max()),4))


def synthetic(gl,luts):
    x = np.linspace(0,16,16385)
    v = np.repeat(x[None,:,None],3,axis=-1)
    b,g,over = encode(v)
    results = {}
    # Keep the texture below the host driver's maximum size.
    for h in (0.,.5,1.,2.,3.,4.):
        y = gl.run(b[:,:-1],g[:,:-1],h)
        error = qerr(y,ref(b[:,:-1],g[:,:-1],h))
        assert error < .02
        neutral = np.rint(y[0,:,1]*1023).astype(int)
        grad = np.diff(neutral)
        assert grad.min() >= 0
        results[str(h)] = dict(pre_lut_max_err_code=error,
            distinct_highlight_codes=len(np.unique(neutral[1024:])),
            grey_18_code=int(neutral[round(.18*1024)]),
            grey_1_2_4_8_code=neutral[[1024,2048,4096,8192]].tolist())
    # All official backlight variants, actual RGBA textures, in a fixed stress
    # matrix. No assertion these H/backlight combinations occur in use.
    rng = np.random.default_rng(1216)
    x = rng.uniform(0,8,(84,128,3))
    x[0,:8] = [[1,0,0],[0,1,0],[0,0,1],[0,0,0],[.18]*3,[.33,.17,.1],[.73,.42,.26],[1]*3]
    b,g,_ = encode(x)
    lut_errors = {}
    for name,tables in luts.items():
        is_hdr = name.endswith('_hdr')
        errors = []
        for i,table in enumerate(tables):
            h = [0.,1.,2.,3.,4.,.5][i]
            a = gl.run(b,g,h,table,int(is_hdr))
            target = lookup(ref(b,g,h) if is_hdr else b,table)
            errors.append(qerr(a,target))
        lut_errors[name] = errors
    worst = max(max(v) for v in lut_errors.values())
    assert worst < 2., worst
    # Compare the previous sRGB storage model when incorrectly treated as a
    # gamma-2.2 P3 base by the OEM shader. Hold the gain experiment separate.
    swatches = np.array([[[.18,.18,.18],[.33,.17,.1],[.73,.42,.26],
                          [.9,.2,.2],[.2,.8,.2],[.08,.08,.9]]])
    to_p3 = np.linalg.solve(P3,xyz([[.64,.33],[.30,.60],[.15,.06]]))
    p3 = mul(swatches,to_p3)
    wrong = np.where(swatches <= .0031308,12.92*swatches,
                     1.055*swatches**(1/2.4)-.055)
    b = np.rint(p3**(1/2.2)*255)/255
    z = np.zeros_like(b)
    correct = gl.run(b,z,2.)
    incorrect = gl.run(np.rint(wrong*255)/255,z,2.)
    reference = hlg(mul(p3,M)/4.)
    assert qerr(correct,reference)<3 and qerr(incorrect,reference)>10
    # Release state and a re-rendered SDR base must not retain gain.
    original = gl.run(b,z,0.,luts['mp_pb_sdr'][2],0)
    gl.run(b,np.ones_like(z),2.,luts['mp_pb_hdr'][2],1)
    fallback = gl.run(b,np.ones_like(z),2.,luts['mp_pb_sdr'][2],0)
    assert np.array_equal(original,fallback)
    lights = np.array([[1.4,0,0],[0,1.4,0],[0,0,1.4],[1.4,1.4,0],
                       [0,1.4,1.4],[1.4,0,1.4],[1.4,1.3,1.5]])
    phase = np.array([[0,0,0,65535],[0,0,65535,65535],[0,0,0,65535],
                      [0,65535,65535,65535],[0,65535,65535,65535],
                      [0,0,65535,65535],[62000,63000,63500,64000]])
    guarded,fade = guard(mul(lights,to_p3),lights,phase)
    assert not fade.any() and np.array_equal(guarded,mul(lights,to_p3))
    return dict(ramp=results,stress_lut_err_code=lut_errors,worst_lut_err_code=worst,
                swatch_p3_max_code_error=qerr(correct,reference),
                swatch_unconverted_709_srgb_max_code_error=qerr(incorrect,reference),
                synthetic_unbleached_colours=len(lights),shader_sdr_after_hdr_bit_exact=True)


def scene_values(raw,p):
    h,w = raw.shape
    cell = raw.reshape(h//4,2,2,w//4,2,2)
    phases = cell.mean(axis=(1,4),dtype='f4').transpose(0,2,1,3).reshape(h//4,w//4,4)
    r,g1,g2,b = np.moveaxis(phases,-1,0)
    rgb = np.stack([r,(g1+g2)*.5,b],-1)
    xyz = mul((rgb-256.)/65279.*[p[0]*p[11],p[11],p[1]*p[11]],p[2:11].reshape(3,3))
    return mul(xyz,TO_P3),mul(xyz,TO_709),np.sort(phases,axis=-1)


def assess(raw,p,i,gl,luts):
    p3,r709,q = scene_values(raw,p)
    h,w = raw.shape
    cells = raw.reshape(h//4,4,w//4,4)
    safe = cells.max(axis=(1,3)) < .98*65279+256
    clipped = cells.min(axis=(1,3)) >= 65408
    protected,fade = guard(p3,r709,q)
    assert np.array_equal(p3[safe],protected[safe])
    assert (fade[clipped] == 1).all() and (fade[safe] == 0).all()
    assert np.ptp(protected[clipped],axis=-1).max() < 1e-5
    # P3 out-of-gamut negatives are counted and excluded from gain estimates.
    b,g,over = encode(protected)
    rgb = mul(protected,M)
    bright = safe & (p3.min(-1)>=0) & (p3.max(-1)>1.) & ~over & (rgb.min(-1)>=0)
    assert bright.any()
    stored = gl.run(b,g,CAP)
    recovered = unhlg(stored[bright])*2**CAP
    error = np.max(abs(recovered-rgb[bright]),-1) / rgb[bright].max(-1)
    p99 = float(np.percentile(error,99)*100)
    assert p99 < 1.25, p99
    # A 2-stop / 180 reference is a stress point, not panel telemetry.
    t = luts['mp_pb_hdr'][1]
    display = gl.run(b,g,2,t)
    sample = np.s_[::6,::5]
    cpu = lookup(ref(b[sample],g[sample],2.),t)
    maxerr = qerr(display[sample],cpu)
    assert maxerr < 2., maxerr
    # Identical unquantized shoulder, white point, matrix and backlight
    # profile; compare *transport* only, after the same OEM LUT.
    target = direct_code(protected,2.)
    unquantized = gl.run(target,np.zeros_like(target),0,t,0)
    alternatives = {'paired8':quality(display,unquantized,bright)}
    for bits in [8,10]:
        single = direct(gl,target,bits,t)
        alternatives['direct'+str(bits)] = quality(single,unquantized,bright)
    assert alternatives['direct10']['p99'] < alternatives['direct8']['p99']
    assert alternatives['direct10']['p99'] < 2.
    old_white = safe & (r709.min(-1)>=1)
    assert old_white.any()
    level = np.rint(1023*display[...,1]).astype(int)
    return dict(i=i,bright_safe_709_pct=pct(safe & (r709.max(-1)>1)),
                bright_safe_p3_in_domain_pct=pct(bright),
                outside_gain_domain_pct=pct(over),
                negative_p3_pct=pct(p3.min(-1)<0),
                clipped_all_16_pct=pct(clipped),
                clipped_p3_channel_spread_p50_before=round(float(np.median(np.ptp(p3[clipped],-1))),4),
                clipped_p3_channel_spread_max_after=round(float(np.max(np.ptp(protected[clipped],-1))),6),
                guard_active_pct=pct(fade>0),guard_touched_safe_pixels=int((safe & (fade>0)).sum()),
                old_hard_white_still_safe_pct=pct(old_white),
                simulated_mp_green_codes_in_old_white=int(len(np.unique(level[old_white]))),
                simulated_mp_green_p5_p95_in_old_white=np.rint(np.percentile(level[old_white],[5,95])).astype(int).tolist(),
                full_weight_p99_relative_error_pct=round(p99,4),sampled_mp_lut_max_err_code=maxerr,
                bright_transport_error_after_lut_code=alternatives)


def clip(name,gl,luts,tmp):
    src = ROOT/'local-verification/remaining-20261214'/name
    part = next(src.glob('*.part'))
    parts = [part]+[src/f for f in ('clip','tail','size','meta.json')]
    initial = {p.name:sha(p) for p in parts}
    folder = tmp/name
    folder.mkdir()
    for p in parts:
        (folder/p.name).write_bytes(p.read_bytes())
    tail = (folder/'tail').read_bytes()
    start = tail.index(b'co64')+12
    frames = []
    with compact(folder,12) as (movie,n):
        assert n==12
        cmd = [DEC,'-v','error','-xerror','-threads','4','-i',movie,'-frames:v','12',
               '-fps_mode','passthrough','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1']
        w,h = 3888,2912
        with movie.open('rb') as f, subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
            try:
                for i in range(n):
                    data = proc.stdout.read(w*h*2)
                    assert len(data)==w*h*2
                    if i not in [0,5,11]: continue
                    f.seek(struct.unpack_from('>Q',tail,start+8*i)[0])
                    hdr = f.read(76)
                    assert hdr[4:8] == b'prrf' and struct.unpack_from('>HH',hdr,16)==(w,h)
                    assert struct.unpack_from('>H',hdr,26)[0] == 65279
                    raw = np.frombuffer(data,'<u2').reshape(h,w)
                    p = np.array(struct.unpack_from('>12f',hdr,28),dtype='f4')
                    frames.append(assess(raw,p,i,gl,luts))
                assert not proc.stdout.read(1) and proc.wait(timeout=5)==0
            finally:
                if proc.poll() is None: proc.kill()
    assert initial == {p.name:sha(p) for p in parts}
    return dict(input_unchanged_sha256=initial,frames=frames)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    luts,lut_meta = read_luts()
    with tempfile.TemporaryDirectory(dir=OUT) as name:
        tmp = Path(name)
        gl = Host(tmp)
        try:
            report = dict(scope="Local GL330 photo QSB, 8-bit base + 8-bit gain, user-space 10-bit LUT samples. No OES, compositor, sensor DR or panel measurements.",
                          controls="P3 gamma 2.2; gain min=0, max=4, gamma=1, offsets=0, capacity=0..4. H=2/LUT ref=180 is simulated; H=4 for full-weight error.",
                          gl=gl.meta,profiles=profile_info(),luts=lut_meta,
                          synthetic=synthetic(gl,luts),
                          input_MB_s_972x728_30p=dict(
                              rgb888_ppm=972*728*30*3/1e6,
                              double_rgb888_ppm=972*728*30*6/1e6,
                              packed_rgb10a2=972*728*30*4/1e6),
                          clips={})
            for take in ('roomref','roomnew','roomfir'):
                report['clips'][take] = clip(take,gl,luts,tmp)
                print(take,report['clips'][take]['frames'][0],flush=True)
            (OUT/'photo-bridge.json').write_text(json.dumps(report,indent=2)+'\n')
        finally:
            gl.r.finish()


if __name__=='__main__': main()
