#!/usr/bin/env python3
"""Build separate, default-off ARM64 OEM spot repair trials on r 24 and 30."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from elftools.elf.elffile import ELFFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OEM = HERE.parent / 'oem'
FUSED = ROOT / 'native-video/experimental/30fps-fix-20261117h/histogram/fused-prototype-i/resident-integration'
DYNAMIC = ROOT / 'native-video/experimental/30fps-dynamic-rows-20261117q'
RATES = {
    24: dict(
        source_dir=FUSED / '24', binary='libx2v_vot24_fusedhist_candidate_20261117i.so',
        receipt=ROOT / 'local-verification/30fps-fix-20261117i/histogram/fused-prototype-i/resident-integration/build-receipt.json',
        deploy_lib='libx2v_vot24_histogram_20261117i.so',
        lib_sha='0485436f1dc43037225929565586452ee15f0c43b7dd4790c71d793f565ec32e',
        profile='x2v-touch-tracking-20261113-aecache-c-trial',
        config_sha='0e3afa43b9510ea10d05a528fc75f8cef47bb46b21199c41661de7682279709e',
        trial='MODE21_C24_V1', readout='C17/HB24', evidence='independent_c24_heldout_raw',
    ),
    30: dict(
        source_dir=DYNAMIC, binary='libx2v_vot30_dynamicrows_20261117q.so',
        receipt=DYNAMIC / 'candidate-receipt.json',
        deploy_lib='libx2v_vot30_dynamicrows_20261117q.so',
        lib_sha='045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6',
        profile='x2v-vot-rates-20261113g/30',
        config_sha='b6ccda058a0d8f31dfde9db3d6ae2c6610f766d17f677ace1f9c74b7cbfb5992',
        trial='MODE21_D30_V1', readout='D18/HB25', evidence='d30_trial_only_sensor_site_registration_pending',
    ),
}
SP_SHA = '631afbb11aba2252a638b7411cca59646221e1e86501da5bcfabdbb638f78dd8'

DPC = r'''
/* Internal @MODE@ A/B. Factory coordinates stay in camera memory. The marker is
 * read at clip start, outside the capture path, and never changes a running clip. */
#define X2V_DPC_MODE "@MODE@"
static uint32_t dpc_sites[X2V_DPC_MAX_SITES];
static struct x2v_dpc_patch dpc_patch[X2V_DPC_MAX_SITES];
static size_t dpc_count;
static _Atomic int dpc_clip;
static _Atomic unsigned dpc_first_state;
static struct {
    uint32_t frame;
    unsigned micros;
    size_t changed;
    int rc;
} dpc_first;

static void report_oem_dpc_first(void)
{
    if (atomic_load_explicit(&dpc_first_state,memory_order_acquire)!=1) return;
    fprintf(stderr,"X2V_DPC apply mode=%s frame=%u rc=%d mapped=%zu repaired=%zu time_us=%u\n",
            X2V_DPC_MODE,dpc_first.frame,dpc_first.rc,dpc_count,dpc_first.changed,dpc_first.micros);
    atomic_store_explicit(&dpc_first_state,2,memory_order_release);
}

static void arm_oem_dpc_clip(void)
{
    report_oem_dpc_first();
    int enabled=0;
    if (dpc_count) {
        int fd=open(LIVE_DIR "/oem-dpc-trial",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if (fd>=0) {
            struct stat st;
            char contents[3];
            if (!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size==2 &&
                read(fd,contents,sizeof contents)==2 && contents[0]=='1' && contents[1]=='\n')
                enabled=1;
            close(fd);
        }
    }
    atomic_store(&dpc_first_state,0);
    atomic_store(&dpc_clip,enabled);
    fprintf(stderr,"X2V_DPC clip mode=%s enabled=%d mapped=%zu\n",X2V_DPC_MODE,enabled,dpc_count);
}

static void load_oem_dpc(void)
{
    const char *want=getenv("X2V_OEM_DPC_TRIAL");
    if (!want || strcmp(want,X2V_DPC_MODE)) return;
    if (pre.g.width!=X2V_DPC_W || pre.g.height!=X2V_DPC_H ||
        pre.g.x0!=16 || pre.g.y0!=32 || pre.g.src_stride_px!=3968 ||
        pre.g.src_rows!=2946 || pre.g.dst_stride_px!=3968) {
        fprintf(stderr,"X2V_DPC OEM mode=%s geometry_rejected\n",X2V_DPC_MODE);
        return;
    }
    uint64_t begin=now_ns();
    FILE *f=fopen("/factory_data/imx861col.bin","rb");
    int err=f ? x2v_dpc_read_col(f,dpc_sites,X2V_DPC_MAX_SITES,&dpc_count) : -1;
    if (f) fclose(f);
    if (err) dpc_count=0;
    fprintf(stderr,"X2V_DPC OEM mode=%s short open=%d sites=%zu elapsed_ms=%u\n",
            X2V_DPC_MODE,err,dpc_count,(unsigned)((now_ns()-begin)/1000000));
}

/* Called with the existing fused owner mutex after its workers have joined.
 * No I/O, allocation, or extra thread on the callback path. */
static void oem_dpc_encode(uint16_t *raster, uint32_t frame)
{
    if (!atomic_load_explicit(&dpc_clip,memory_order_relaxed)) return;
    const unsigned observe=atomic_load_explicit(&dpc_first_state,memory_order_relaxed)==0;
    const uint64_t begin=observe ? now_ns() : 0;
    const size_t stride=pre.g.dst_stride_px;
    size_t changed=0;
    int rc=x2v_dpc_repair(raster,stride,stride*pre.g.height,dpc_sites,dpc_count,dpc_patch,&changed);
    if (observe) {
        dpc_first.frame=frame;
        dpc_first.changed=changed;
        dpc_first.rc=rc;
        dpc_first.micros=(unsigned)((now_ns()-begin)/1000);
        atomic_store_explicit(&dpc_first_state,1,memory_order_release);
    }
}

'''


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def one(t, a, b):
    if t.count(a) != 1:
        raise ValueError(f'missing or ambiguous anchor: {a!r}')
    return t.replace(a, b, 1)


def elf_abi(path):
    with path.open('rb') as f:
        e = ELFFile(f)
        versions = {}
        vr = e.get_section_by_name('.gnu.version_r')
        if vr:
            for version, items in vr.iter_versions():
                for item in items:
                    versions[item['vna_other']] = (version.name, item.name)
        idx = e.get_section_by_name('.gnu.version')
        imports, exports = {}, {}
        for i, sym in enumerate(e.get_section_by_name('.dynsym').iter_symbols()):
            if not sym.name:
                continue
            n = idx.get_symbol(i)['ndx'] if idx else None
            target = imports if sym['st_shndx'] == 'SHN_UNDEF' else exports
            target[sym.name] = (sym['st_info']['bind'], sym['st_other']['visibility'],
                                versions.get(n & 0x7fff) if isinstance(n, int) else None)
        deps = [x.needed for x in e.get_section_by_name('.dynamic').iter_tags() if x.entry.d_tag == 'DT_NEEDED']
        return e.header.e_machine, deps, imports, exports


def build(fps, out, *, product=False, preview=None):
    p = RATES[fps]
    ds = p['source_dir']
    baseline = ds / p['binary']
    old_obj = ds / 'resident.o'
    orig = ds / 'resident.c'
    r = json.loads(p['receipt'].read_text())
    verified = next(x for x in r['outputs'] if x['fps'] == fps)
    if verified['path'] != str(baseline) or verified['sha256'] != p['lib_sha'] or sha(baseline) != p['lib_sha']:
        raise ValueError('baseline differs from r release receipt')
    if r.get('sources') and sha(orig) != r['sources'][str(orig)]:
        raise ValueError('baseline resident source differs from release receipt')
    profile = ROOT / 'releases/x2v-20261116b/files/blackbox' / p['profile']
    sp, conf = (profile / f'imx861bqr_hb722.{ext}' for ext in ('sp', 'conf'))
    if sha(sp) != SP_SHA or sha(conf) != p['config_sha']:
        raise ValueError('profile differs from r release pins')
    cc = next(x.copy() for x in r['commands'] if '-c' in x and x[-1] == str(old_obj))
    ld = next(x.copy() for x in r['commands'] if '-shared' in x and x[-1] == str(baseline))
    source_sha = sha(orig)
    out.mkdir(parents=True, exist_ok=False)
    t = orig.read_text()
    t = one(t, '#include <stdio.h>', '#include <stdio.h>\n#include "oem_spotmap.h"')
    dpc = DPC.replace('@MODE@', p['trial'])
    if product:
        # The signed-off session selects the exact geometry. Do not depend on
        # an ephemeral A/B marker which disappears on reboot or standby.
        start = dpc.index('    int enabled=0;')
        end = dpc.index('    atomic_store(&dpc_first_state', start)
        dpc = dpc[:start] + '    int enabled = dpc_count != 0;\n' + dpc[end:]
        dpc = dpc.replace('X2V_OEM_DPC_TRIAL', 'X2V_OEM_DPC_PROFILE')
    t = one(t, 'static void preprocess(', dpc + 'static void preprocess(')
    t = one(t, '        preprocess(src, enc.fr[fs].va, black, histogram_packet);',
               '        preprocess(src, enc.fr[fs].va, black, histogram_packet);\n'
               '        oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4));')
    t = one(t, '    int e = prr_pre_init(&pre, &geom, SENSOR_WHITE, 0.0f, 1) ? ENOMEM : 0;',
               '    int e = prr_pre_init(&pre, &geom, SENSOR_WHITE, 0.0f, 1) ? ENOMEM : 0;\n'
               '    if (!e) load_oem_dpc();')
    prefix, begin = t.split('static int begin_clip(const char *dir, int mode)', 1)
    begin, rest = begin.split('/* Under S.mu:', 1)
    begin = one(begin, '    atomic_store(&S.state, ST_RECORDING);',
                '    arm_oem_dpc_clip();\n    atomic_store(&S.state, ST_RECORDING);')
    t = prefix + 'static int begin_clip(const char *dir, int mode)' + begin + '/* Under S.mu:' + rest
    t = one(t, '    for (;;) {\n        fd = open(LIVE_DIR "/command", O_RDONLY | O_CLOEXEC);',
               '    for (;;) {\n        report_oem_dpc_first();\n'
               '        fd = open(LIVE_DIR "/command", O_RDONLY | O_CLOEXEC);')
    # Emit promptly even if stop/release comes before the controller's next poll.
    prefix, finish = t.split('static void end_clip(unsigned seq)', 1)
    finish = one(finish, '    while (atomic_load(&S.in_flight)) usleep(1000);',
                 '    while (atomic_load(&S.in_flight)) usleep(1000);\n    report_oem_dpc_first();')
    t = prefix + 'static void end_clip(unsigned seq)' + finish
    if preview is not None:
        t = preview(t, out)
    src = out / 'resident.c'
    src.write_text(t)
    first_inc = cc.index('-I')
    cc[first_inc:first_inc] = ['-I', str(OEM), '-I', str(ds)]
    commands = []
    for source, stem in ((src, 'resident'), (OEM / 'oem_spotmap.c', 'oem_spotmap')):
        cmd = cc.copy()
        cmd[cmd.index('-c') + 1] = str(source)
        cmd[-1] = str(out / f'{stem}.o')
        commands.append(cmd)
    output = out / f'libx2v_vot{fps}_oemdpc_candidate_20261209.so'
    ld = [str(out / 'resident.o') if x == str(old_obj) else x for x in ld]
    ld.insert(ld.index('-o'), str(out / 'oem_spotmap.o'))
    ld[-1] = str(output)
    commands.append(ld)
    env = dict(os.environ)
    env.setdefault('ZIG_LOCAL_CACHE_DIR', str(out / '.zig-cache'))
    for cmd in commands:
        subprocess.run(cmd, cwd=ROOT, env=env, check=True)

    am, an, ai, ae = elf_abi(baseline)
    bm, bn, bi, be = elf_abi(output)
    added = {n: v for n, v in bi.items() if n not in ai}
    if am != bm or bm != 'EM_AARCH64' or an != bn or ae != be or any(bi.get(n) != v for n, v in ai.items()):
        raise ValueError('existing resident ABI changed')
    if any('__isoc' in n or n == '__errno_location' for n in added):
        raise ValueError('new host-only libc import')
    if any('GLIBC_' in v[2][1] for v in added.values() if v[2]):
        raise ValueError('new host-versioned libc import')
    evidence = dict(
        phase='arm64_compile_link_only', installed=False, fps=fps, output=str(output),
        sha256=sha(output), bytes=output.stat().st_size,
        base_sha256=p['lib_sha'], deployed_lib=p['deploy_lib'], base_source_sha256=source_sha,
        candidate_source_sha256=sha(src), oem_source_sha256=sha(OEM / 'oem_spotmap.c'),
        oem_header_sha256=sha(OEM / 'oem_spotmap.h'),
        main_reused_objects={x: sha(x) for x in ld if x.endswith('.o') and not x.startswith(str(out))},
        readout=p['readout'], sensor_registration=p['evidence'], profile_sp_sha256=SP_SHA,
        profile_conf_sha256=p['config_sha'], output_bayer_crop=[16, 32, 3888, 2912],
        source_transport=[3920, 2946, 7936], default_enabled=False, raw_encoder_only=True,
        internal_trial_env=f"X2V_OEM_DPC_TRIAL={p['trial']}", marker='/tmp/x2v-live/oem-dpc-trial',
        marker_exact_bytes='310a', marker_sample_point='begin_clip once',
        abi=dict(machine=bm, exports_unchanged=True, existing_imports_unchanged=True,
                 needed_unchanged=True, added_imports=added), commands=commands,
    )
    if product:
        for key in ('internal_trial_env','marker','marker_exact_bytes','marker_sample_point'):
            del evidence[key]
        evidence.update(session_profile=p['trial'], default_enabled=True,
                        activation='matching X2V_OEM_DPC_PROFILE + geometry + valid local map')
    (out / 'receipt.json').write_text(json.dumps(evidence, indent=2) + '\n')
    print(json.dumps({k: v for k, v in evidence.items() if k not in ('commands', 'main_reused_objects')}, indent=2))


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('fps', type=int, choices=RATES)
    a.add_argument('out', type=Path)
    opts = a.parse_args()
    build(opts.fps, opts.out.resolve())
