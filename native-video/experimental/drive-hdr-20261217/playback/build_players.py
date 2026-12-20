"""Build two *offline* playback candidates from exact, separately verified sources."""
import hashlib,importlib.util,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from elftools.elf.elffile import ELFFile
from fixtures import ROOT,HERE,OUT,OLD,PAIR,sha,d2,c9
from guard import one

BASE=OUT/'native'
ROLL=HERE.parent/'rolloff/x2v_rolloff.h'
BUILDER=ROOT/'native-video/experimental/prores-raw-encoder/build.py'
TARGETS={'P':OLD/'player-detail','R':PAIR/'reclaim'}
RECEIPTS={
    'P':'82d013f69a0256cfdce510e5a3f00993bd755613ace6bb3101d6a9c4e95fdd32',
    'R':'f1d6ff290cddda8825535658ea936d84154def95e958f09e45cc1183f73a14f4'
}
DPC={
    'P':'33089647bb0e078eab2e5ac03b894518600f112b5fa0804f7b6b67f16216595b',
    'R':'1f894e8349b7d27aaf538763cfe0db9f8d9840407e47304761057446b3385864',
}
SHOULDER='99af8b5ae0bf630bac26ebd1a62b4d78a5627aa45ad2351eaf28017720524b63'
ROLL_SHA='893338025dae9d7af4788ba960bb891b1c46bb5fbeeecaef6378216ce1ec779f'
BUILD_SHA='2471380f96d43089878c586c1c030d236aae0d38fc4d633292c1ea044beb735b'


def digest(p):return sha(p.read_bytes())


def between(s,first,last,change):
    i=s.index(first);j=s.index(last,i)
    return s[:i]+change+s[j:]


def shoulder(s):
    # The phase detector retains its original .625 threshold. Protect
    # chromaticity in linear light. A fade towards the same peak commutes
    # with a scalar knee: scale*(rgb+(peak-rgb)*fade).
    s=between(s,'/* Only for','\n#ifndef','''/* Common SDR C2 rolloff. Do not change the calibrated CFA fade gate. */''')
    s=one(s,'#define X2V_DISPLAY_KNEE 0.625f',
          '#include "x2v_rolloff.h"\n#define X2V_DISPLAY_KNEE 0.625f')
    s=between(s,'    const float k = X2V_DISPLAY_KNEE','\n}\n#if defined(__aarch64__)', '''    float x=rgb[0]>rgb[1]?rgb[0]:rgb[1];
    if(rgb[2]>x)x=rgb[2];
    if(x<=.5f)return;
    float t=dr_fade(rgb,x,sums,norm), f=x2v_roll_scale(x);
    for(int i=0;i<3;i++)rgb[i]=(rgb[i]+(x-rgb[i])*t)*f;''')
    s=one(s,'    const float k = X2V_DISPLAY_KNEE, s = 1.f-k;',
          '    const float k = X2V_DISPLAY_KNEE;')
    s=between(s,'    if (vmaxvq_f32(peak) <=','    const float32x4_t rgbmin=', '''    if(vmaxvq_f32(peak)<=2048.f)return;
    /* x2v_roll_scale in four lanes: d=max(x-.5,0).
     * F(x)/x=(.5+5d+16d^2)/(.5+5d+16d^2+16d^3).
     * Exact unity on all low/negative lanes. One positive vector divide. */
    const float32x4_t d=vmulq_n_f32(vmaxq_f32(vdupq_n_f32(0),
            vsubq_f32(peak,vdupq_n_f32(2048.f))),1.f/4095.f);
    const float32x4_t dx16=vmulq_n_f32(d,16.f);
    const float32x4_t n=vfmaq_f32(bias,d,vaddq_f32(dx16,vdupq_n_f32(5.f)));
    const float32x4_t f=vdivq_f32(n,vfmaq_f32(n,vmulq_f32(d,d),dx16));
''')
    s=one(s,'const float32x4_t white=vminq_f32(peak,vdupq_n_f32(4095.5f));',
          'const float32x4_t white=vfmaq_f32(bias,vsubq_f32(peak,bias),f);')
    # The optional scalar cell path is used by non-ARM host checks.
    i=s.index('static inline void dr_shoulder_cell')
    return s[:i]+s[i:].replace('4095.f*X2V_DISPLAY_KNEE+.5f','2048.f')


def motion(s,h):
    # Keep P6 RGB triplets and the original gamma lookup; replace only the
    # exposure mapping. The player already initialises tables before workers.
    s=between(s,'static uint8_t m_gamma','static float m_value','''static uint8_t m_gamma[20*512+1];
static struct x2v_roll_lut m_table;
''')
    s=between(s,'static float m_shoulder(', 'void x2v_motion_tables(', '')
    s=between(s,'    for(unsigned i=0;i<=5u*512;i++)','\n}\nstatic inline uint8_t m_encode',
              '    x2v_roll_init(&m_table);')
    s=between(s,'    float inv=1.f;uint8_t gain=0;', '    uint8_t *base=v->motion_base+off,*map=',
              '''    const struct x2v_roll roll=x2v_roll_fast(&m_table,x);
    const float inv=roll.scale;
    const uint8_t gain=(uint8_t)lrintf(255.f*roll.gain);
''')
    s=between(s,'    if(vmaxvq_f32(peak)>.625f)', '    } else memset(gain,0,12);', '''    if(vmaxvq_f32(peak)>.5f) {
        float inv[4];
        for(int i=0;i<4;i++){
            const struct x2v_roll roll=x2v_roll_fast(&m_table,peak[i]);
            inv[i]=roll.scale;
            gain[3*i]=gain[3*i+1]=gain[3*i+2]=(uint8_t)lrintf(255.f*roll.gain);
        }
        for(int k=0;k<3;k++)x[k]=vmulq_f32(x[k],vld1q_f32(inv));
''')
    part=h[h.index('static inline void dr_shoulder_neon('):].split('#endif',1)[0]
    part=one(part,'dr_shoulder_neon(float32x4_t rgb[3], const float32x4_t sums[4])',
             'm_shoulder4(float32x4_t rgb[3],const float32x4_t sums[4],float32x4_t *fade)')
    part=one(part,'        const float32x4_t white=', '        *fade=t;\n        const float32x4_t white=')
    return between(s,'static inline void m_shoulder4(', 'static inline void m_top8(',part)


def static_hdr(s):
    s=between(s,'    const float d=fmaxf(0.f,peak-.625f);','    for(int j=0;j<3;j++){\n        p3[j]=fmaxf', '''    const struct x2v_roll roll=x2v_roll_pair(peak);
    out->gain_limited+=roll.gain>=1.f;
    const uint8_t gain=(uint8_t)lrintf(roll.gain*255.f);
''')
    s=one(s,'unit(p3[j]/ratio)','unit(p3[j]*roll.scale)')
    return one(s,'exp2f(unit(stops*.25f)*out->h-out->h)/ratio',
               'exp2f(roll.gain*out->h-out->h)*roll.scale')


def staged(tag,d,curve=True):
    parent=TARGETS[tag]
    receipt=parent/'receipt.json'
    assert digest(receipt)==RECEIPTS[tag]
    r=json.loads(receipt.read_text())
    pkg=d2 if tag=='P' else c9
    assert digest(parent/'release-player')==pkg['files'][pkg['player']]
    assert digest(parent/'x2v_prr_play')==r['sha256']
    assert digest(ROLL)==ROLL_SHA and digest(BUILDER)==BUILD_SHA
    src=parent/'src'
    assert all(digest(src/k)==v for k,v in r['sources'].items())
    assert digest(src/'display_dpc.h')==DPC[tag] and digest(src/'display_shoulder.h')==SHOULDER
    shutil.copytree(src,d)
    if curve:
        shutil.copyfile(ROLL,d/ROLL.name)
        h=shoulder((src/'display_shoulder.h').read_text())
        (d/'display_shoulder.h').write_text(h)
        if tag=='R':
            (d/'prr_view.c').write_text(motion((src/'prr_view.c').read_text(),h))
            (d/'hdr_frame.c').write_text(static_hdr((src/'hdr_frame.c').read_text()))
    return r


def manifest(folder,files):
    return {f.name:digest(f) for f in sorted(folder.iterdir()) if f.is_file() and f.name in files}


def loaded(file):
    with file.open('rb') as f:
        e=ELFFile(f)
        assert e['e_type']=='ET_DYN' and e['e_machine']=='EM_AARCH64'
        return (e['e_entry'],[dict(seg.header) for seg in e.iter_segments()],
                {s.name:(s['sh_addr'],s['sh_size'],s['sh_flags'],sha(s.data()))
                 for s in e.iter_sections() if s['sh_flags']&2})


def compile_one(work,tag,variant):
    directory=work/tag/variant
    directory.mkdir(parents=True)
    src=directory/'src'
    orig=staged(tag,src,variant!='original')
    spec=importlib.util.spec_from_file_location('build_local',BUILDER)
    compiler=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compiler)
    compiler.P,compiler.B=src,directory
    sources=[*compiler.TARGETS['x2v_prr_play'],'oem_spotmap.c']
    if tag=='R':sources+=['hdr_frame.c','publish.c']
    log=[]
    report=compiler.build('x2v_prr_play',sources,log,['-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA'])
    for key in ('needed','exports','imports'):
        assert report[key]==orig[key],(key,set(report[key])^set(orig[key]))
    stripped=directory/'release-player'
    cmd=log[-1].copy()
    cmd.insert(cmd.index('--entry=_start'),'--strip-all')
    cmd[-1]=str(stripped)
    subprocess.run(cmd,check=True,timeout=30)
    assert loaded(stripped)==loaded(directory/'x2v_prr_play')
    if variant=='original':
        assert digest(stripped)==digest(TARGETS[tag]/'release-player')
    dependencies=manifest(compiler.S/'lib64',compiler.LIBS)
    data=stripped.read_bytes()
    assert b'--compact-motion' in data and b'--banks' in data and b'seekable' in data
    assert (b'--hdr-motion' in data)==(b'--hdr-dir' in data)==(tag=='R')
    assert b'P5\n' not in data
    return dict(sha256=digest(stripped),bytes=len(data),source=report['sources'],
                headers={f.name:digest(f) for f in sorted(src.glob('*.h'))},
                oem_dependencies=dependencies,imports=report['imports'],exports=report['exports'],
                needed=report['needed'],unstripped_same_mapped_sections=True),stripped


def build():
    BASE.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        d=Path(tmp)
        os.environ.update(TMPDIR=tmp,ZIG_LOCAL_CACHE_DIR=str(d/'zig-local'),
            ZIG_GLOBAL_CACHE_DIR=str(d/'zig-global'),PYTHONDONTWRITEBYTECODE='1')
        version=subprocess.check_output([sys.executable,'-B','-m','ziglang','version'],text=True).strip()
        info=dict(scope='AArch64 offline only; not installed',arch='aarch64-linux-gnu',abi='Bionic',
            zig=version,builder=BUILD_SHA,rolloff=ROLL_SHA,transform=digest(Path(__file__)),
            p5=False,installed=False)
        outputs={}
        for tag,archive in [('P',d2),('R',c9)]:
            parent,_=compile_one(d,tag,'original')
            report,binary=compile_one(d,tag,'candidate')
            repeat,duplicate=compile_one(d,tag,'repeat')
            assert report==repeat and binary.read_bytes()==duplicate.read_bytes()
            target=BASE/tag/'release-player'
            outputs[tag]=(binary,target)
            report.update(artifact=str(target.relative_to(ROOT)),baseline=archive['version'],
                package=archive['sha256'],baseline_player=parent['sha256'],reproduced=True,
                hdr=(tag=='R'),extra_gate='--hdr-motion and explicit open-hdr' if tag=='R' else None)
            info[tag]=report
            print(tag,report['sha256'],report['bytes'],flush=True)
        for source,target in outputs.values():
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(source,target)
            target.chmod(0o755)
        (BASE/'players.json').write_text(json.dumps(info,indent=2)+'\n')


if __name__=='__main__':
    build()

