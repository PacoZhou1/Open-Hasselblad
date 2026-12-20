"""No device or listener. Real local MOV bytes, injected decoder and tmpfs pressure."""
from tight import STAGE,WORK,HERE,ROOT,digest,one
from pathlib import Path
import json,os,struct,subprocess,tempfile,shutil
os.environ.update(TMPDIR=str(WORK),CLANG_MODULE_CACHE_PATH=str(WORK/'modules'))
LOCAL=ROOT/'local-verification'
src=LOCAL/'recovery-20261216/afternoon/172827'
refs=WORK.parent/'afternoon'
movie=src/'subset.mov'
arch=json.loads((WORK/'receipt.json').read_text())
assert all(digest(STAGE/k)==v for k,v in arch['sources'].items())
seed=(HERE.parents[3]/'quality-20261214/test_playback_io.c').read_text()
seed=seed[:seed.index('int duss_hal_msdec_decstrm(')]
seed=seed.replace('PRR_DHDR_WIDTH,64','PRR_DHDR_WIDTH,3888').replace('PRR_DHDR_HEIGHT,48','PRR_DHDR_HEIGHT,2912')
old=(HERE.parent/'test_still.c').read_text()
code=seed+old[:old.index('static void done(')]+(HERE/'check.inc').read_text()
code+=old[old.index('int main('):old.index('    apply_cmd(&v,"pause");\n    assert(v.phase==PH_PAUSED&&v.out_w==972&&v.index==0);')]
code+=(HERE/'body.inc').read_text()
sites=sorted(set(json.loads((LOCAL/'shutter-20261213/private/col-projected.json').read_text())[0]))
data=bytearray(struct.pack('<I'+'I'*len(sites),len(sites),*sites))
b=movie.read_bytes();offsets=struct.unpack_from('>3Q',b,b.rindex(b'co64')+12)
dec=LOCAL/'false-colour-20261110/decoder/ffmpeg'
cmd=[dec,'-v','error','-xerror','-threads','4','-i',movie,'-frames:v','3',
     '-fps_mode','passthrough','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1']
frames=subprocess.check_output(cmd,timeout=25)
stride=3888*2912*2
assert len(frames)==stride*3
for k,p in enumerate(offsets):
    data.extend(struct.pack('<12f',*struct.unpack_from('>12f',b,p+28)))
    data.extend(frames[k*stride:(k+1)*stride])
report=dict(mock_decoder=True,tmpfs_model_bytes=32<<20,reserve_bytes=8<<20,
            max_allocated_data_bytes_4k=1039*4096,arm_sha256=digest(WORK/'x2v_prr_play'))
with tempfile.TemporaryDirectory(dir=WORK) as td:
    d=Path(td)
    (d/'state.c').write_text(code)
    publish=(STAGE/'publish.c').read_text()
    publish=one(publish,'if(fstatvfs(fd,&v))','extern int model_space(int,struct statvfs *);if(model_space(fd,&v))')
    (d/'publish.c').write_text(publish)
    clip=d/'X2V_PRR_20261216_172827.mov';shutil.copyfile(movie,clip)
    for sanitizer in ('address,undefined','thread'):
        run=d/sanitizer;run.mkdir()
        subprocess.run(['clang','-std=c11','-O1','-g','-D_DARWIN_C_SOURCE','-DX2V_GALLERY_METADATA',
            '-DX2V_LOCAL_DPC','-fsanitize='+sanitizer,'-fno-sanitize-recover=all','-I',STAGE,d/'state.c',
            *[STAGE/(n+'.c') for n in ('prr_movr','prr_view','oem_spotmap','hdr_frame')],
            d/'publish.c','-o',d/'probe'],check=True)
        p=subprocess.run([d/'probe',clip.name,run,refs,run/'hdr'],cwd=d,input=data,capture_output=True,timeout=40)
        if p.returncode:print(p.stderr.decode()[:1600],flush=True);p.check_returncode()
        report[sanitizer]=p.stdout.decode().strip()
        assert not (run/'hdr').exists()
        print(sanitizer,report[sanitizer],flush=True)
(WORK/'state.json').write_text(json.dumps(report,indent=2)+'\n')
