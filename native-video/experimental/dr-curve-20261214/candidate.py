"""Offline only. Build a 13b playback variant and optional video SUB gamma A/B file.

The native player receives decoded samples only. The IQ option is a *separate* test:
a shared colour output may also feed a proxy. It is never selected or staged here.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "local-verification/dr-curve-20261214"
PLAYER = ROOT / "local-verification/quality-20261212/play-_ri10aka/player"
VIEW = PLAYER / "src/prr_view.c"
IQ = HERE.parent / "x2v-bugfix-20261110/reference-iq/hb722_reference_20261110c.bin"
sys.path[:0] = [str(HERE.parent / x) for x in ("high-iso-20261213", "prores-raw-encoder")]
K = 5 / 8
PIN_VIEW = "b0f04a85a643361a508528c07fa26a97afc71d111c80c4473bb6a724fb1cc609"
PIN_IQ = "c3332f46040ba29098abe520076bc511df78ee58238ba1c72f485af20c2e985d"
PIN_OEM = "ce58c7e668fd41af0547e0df7d8545159a3ab2619ad4eabb8931544dadb81436"
PIN_PLAYER = "a9a068a00e3bd71024cc606e576a52e0c23aa35880c7c76ac43392893b0cabc9"
PIN_DPC = "690efd66d18bd5f2d05250351edcfd5a81989b546095f6499586da27a181dca5"


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def h(data):
    return hashlib.sha256(data).hexdigest()


def shoulder(lin, sorted_phases=None):
    """Player: common chromaticity-preserving ratio, with continuous unit slope at K."""
    x = np.max(lin, axis=-1, keepdims=True)
    d = np.maximum(x - K, 0.)
    out = lin * ((K + d/(1. + d/(1. - K))) / np.maximum(x, K))
    if sorted_phases is not None:
        def smooth(v,lo,hi):
            t=np.clip((v-lo)/(hi-lo),0.,1.)
            return t*t*(3.-2.*t)
        ph=np.asarray(sorted_phases)
        a,b,c=np.split(ph[...,:3],3,axis=-1)
        partial=(smooth(a,12288.,31744.)*smooth(b,29696.,49152.)*
                 smooth(c,55296.,64512.)*smooth(lin.min(-1,keepdims=True),.25,.625)*.96875)
        full=smooth(a,64512.,65408.)
        t=(partial+(1.-partial)*full)*smooth(x,K,1.)
        out+=(np.minimum(x,1.)-out)*t
    return out


def phase_order(a,scale=4):
    """Compute then sort four per-phase means. Keep both greens separate."""
    hh,ww=a.shape
    box=a.reshape(hh//scale,scale//2,2,ww//scale,scale//2,2)
    phases=box.mean(axis=(1,4)).transpose(0,2,1,3).reshape(hh//scale,ww//scale,4)
    return np.sort(phases,axis=-1)


def live(lin, extra):
    """Preview: entry x in [0,1], simulation factor E>=1; no new hard clip.

    Floor is identical for E*x<=K. E=1 is identity, E*x=E maps to 1.
    c=(E-1)/((E-K)*(1-K)) keeps the curve monotone also along the EV axis.
    """
    x = np.clip(lin, 0., 1.) * extra
    d = np.maximum(x - K, 0.)
    c = (extra-1.) / ((extra-K)*(1.-K))
    return np.where(x <= K, x, K + d/(1. + c*d))


def srgb(x):
    v = np.clip(x, 0., 1.)
    return np.where(v <= .0031308, 12.92*v, 1.055*v**(1/2.4)-.055)


def gamma_luts(save=False):
    import oem_iq as iq
    reference = IQ.read_bytes()
    check(h(reference) == PIN_IQ and h(iq.data) == PIN_OEM, "unexpected reference or firmware")
    ev = iq.root.child("camera").vec("gamma_simulation_ev").astype(float)/256.
    check(ev.shape == (31,) and ev[0] == 0 and ev[-1] == 5 and np.all(np.diff(ev)>0), "EV axes")
    routes = [(k, n) for k, v in iq.tuning.items() for n in v.items("sub_gamma_normal")]
    check(len(routes) == 1 and routes[0][0] == 'global', 'wrong gamma destination')
    node = routes[0][1]
    extra = 2.**ev[:,None]
    x = np.arange(257, dtype=float)[None,:]/256.
    standard = np.rint(srgb(x * extra) * 1023.).astype("<i4")
    table = np.rint(srgb(live(x, extra)) * 1023.).astype("<i4")
    protected = (extra*x <= K) | (extra == 1.) | (x == 1.)
    check(np.array_equal(table[protected], standard[protected]), "endpoints, EV0 or midtones")
    check(np.all(np.diff(table,axis=0)>=0) and np.all(np.diff(table,axis=1)>=0), "nonmonotonic")
    check(table.min()==0 and table.max()==1023 and np.all(table<=standard), "range")
    result = bytearray(reference)
    permitted = np.zeros(len(reference), dtype=bool)
    bounds = {}
    for field in ["r_lut","g_lut","b_lut"]:
        p = node.field(field)
        check(p and iq.at(p+iq.at(p)) == table.size, field)
        start = p + iq.at(p) + 4
        end = start + table.nbytes
        check(reference[start:end] == standard.tobytes(), "reference differs: " + field)
        # EV0 is immutable, not merely numerically close.
        permitted[start+257*4:end] = True
        result[start:end] = table.tobytes()
        bounds[field] = [start,end]
    delta = np.frombuffer(reference, 'u1') != np.frombuffer(result, 'u1')
    check(delta.any() and not delta[~permitted].any(), "change outside positive-EV gamma")
    path = OUT / "sub-gamma-only/hb722_reference_shoulder_1214.bin"
    if save:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(result)
    receipt = dict(input_sha256=PIN_IQ, output_sha256=h(result), bytes_changed=int(delta.sum()),
                   byte_bounds_end_exclusive=bounds, saved=save,
                   endpoint_equality=True, gamma_zero_unchanged=True, knee_lut_unchanged=True,
                   extra_axis_ev=ev.tolist(), scope="global.sub_gamma_normal only; video-process test IQ clone; not staged")
    return standard, table, ev, receipt


def modified():
    check(h(VIEW.read_bytes()) == PIN_VIEW, "unexpected renderer")
    original = VIEW.read_text()
    marker = '        int32_t idx[3][4];'
    before = """            o[0] = enc(v, m[0] * R + m[1] * G + m[2] * B);
            o[1] = enc(v, m[3] * R + m[4] * G + m[5] * B);
            o[2] = enc(v, m[6] * R + m[7] * G + m[8] * B);"""
    after = """            float rgb_out[3] = {
                m[0] * R + m[1] * G + m[2] * B,
                m[3] * R + m[4] * G + m[5] * B,
                m[6] * R + m[7] * G + m[8] * B
            };
            dr_shoulder_scalar(rgb_out,acc,norm);
            for (int c=0; c<3; ++c) o[c] = enc(v, rgb_out[c]);"""
    check(original.count(marker)==1 and original.count(before)==1, 'renderer shape')
    return (original.replace('#define BLACK ', '#include "display_shoulder.h"\n#define BLACK ')
            .replace(marker, '        dr_shoulder_neon(ch,q);\n'+marker).replace(before,after))


def display_repair(source):
    check(h(source.encode()) == PIN_DPC, "unreviewed display DPC")
    before = """        for (int c=0;c<3;c++) {
            float u=v->k0[c];
            for (int a=0;a<4;a++) u+=v->k[c][a]*sum[a];
            dst[c]=v->lut[u>=4095?4095:u>0?(int)u:0];
        }"""
    after = """        float patched[3];
        for (int c=0;c<3;c++) {
            float u=v->k0[c];
            for (int a=0;a<4;a++) u+=v->k[c][a]*sum[a];
            patched[c]=u;
        }
        dr_shoulder_cell(patched,sum);
        for (int c=0;c<3;c++) {
            float u=patched[c];
            dst[c]=v->lut[u>=4095?4095:u>0?(int)u:0];
        }"""
    check(source.count(before)==1, 'display repair shape')
    return '#include "display_shoulder.h"\n'+source.replace(before,after)


def player_source():
    s=(PLAYER/'src/prr_play.c').read_text()
    fn='static void handle_client('
    check(s.count(fn)==1,'player entry changed')
    start=s.index('    size_t n = 0;',s.index(fn))
    stop=s.index('    if (!strncmp(req, "POST /cmd", 9))',start)
    s=s[:start]+'''    char *body=x2v_request(fd,req,sizeof req);
    if (!body) { write_http(fd,400,"text/plain",NULL,0); return; }
'''+s[stop:]
    return s.replace(fn,'#include "cmd_stream.h"\n'+fn)


def build_player():
    """Rebuild only the player; fail if linked interface, source or other dependencies drifted."""
    import build as app
    info = json.loads((PLAYER/'receipt.json').read_text())
    target = 'x2v_prr_play'
    release = json.loads((ROOT/'releases/x2v-20261213b-drive/manifest.json').read_text())
    check(release['runtime']['/system/bin/x2v_prr_play_20261212b']==PIN_PLAYER,
          '13b manifest mismatch')
    check(info['sha256']==PIN_PLAYER==h((PLAYER/target).read_bytes()), '13b player mismatch')
    dst = OUT/'player'
    src = dst/'src'
    src.mkdir(parents=True, exist_ok=True)
    for p in (PLAYER/'src').iterdir():
        check(p.suffix in ('.c','.h') and p.is_file(), 'source layout')
        if p.suffix == '.c':
            check(h(p.read_bytes())==info['sources'][p.name], p.name)
            original = HERE.parent/('standby-usb-noise-20261209/oem' if p.name=='oem_spotmap.c' else
                                    'prores-raw-encoder')/p.name
            check(h(original.read_bytes())==info['sources'][p.name], 'current source drift: '+p.name)
        if p.name=='display_dpc.h':
            (src/p.name).write_text(display_repair(p.read_text()))
        elif p.name!='prr_view.c':
            shutil.copyfile(p,src/p.name)
    (src/'prr_view.c').write_text(modified())
    (src/'prr_play.c').write_text(player_source())
    shutil.copyfile(HERE/'cmd_stream.h',src/'cmd_stream.h')
    shutil.copyfile(HERE/'display_shoulder.h',src/'display_shoulder.h')
    for name in ('ZIG_LOCAL_CACHE_DIR', 'ZIG_GLOBAL_CACHE_DIR'):
        os.environ[name] = str(OUT/name.lower())
    app.P,app.B = src,dst
    app.built.clear()
    result = app.build(target, [*app.TARGETS[target],'oem_spotmap.c'], [],
                       ['-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA'])
    for key in ('needed','imports','exports'):
        check(result[key]==info[key], key+' changed')
    check({k for k,v in result['sources'].items() if info['sources'][k]!=v}=={'prr_view.c','prr_play.c'},
          'unexpected source difference')
    result.update(base_sha256=PIN_PLAYER, scope='playback only; not installed',
                  flags=['-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA'],
                  display_dpc_header=h((src/'display_dpc.h').read_bytes()),
                  command_header=h((src/'cmd_stream.h').read_bytes()),
                  shoulder_header=h((src/'display_shoulder.h').read_bytes()))
    (dst/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--iq',action='store_true',help='save local positive-EV SUB gamma test copy')
    ap.add_argument('--player',action='store_true',help='cross-compile a local playback-only build')
    args=ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    _,_,_,iq_receipt=gamma_luts(args.iq)
    (OUT/'gamma.json').write_text(json.dumps(iq_receipt,indent=2)+'\n')
    print('IQ', iq_receipt['output_sha256'], 'saved' if args.iq else 'dry-run')
    if args.player:
        print('Player', build_player()['sha256'], 'offline only')
