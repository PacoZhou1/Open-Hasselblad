"""No live transport. Full B5 C control loop, local MOV, decoder stubs + decoded samples."""
from still_player import STAGE,WORK,HERE,ROOT,OUT,digest,stage
from samples import LOCAL,frames,pb
from pathlib import Path
import json,struct,subprocess,tempfile,shutil
import numpy as np
stage()
seed=(HERE.parents[2]/'quality-20261214/test_playback_io.c').read_text()
seed=seed[:seed.index('int duss_hal_msdec_decstrm(')]
seed=seed.replace('PRR_DHDR_WIDTH,64','PRR_DHDR_WIDTH,3888').replace('PRR_DHDR_HEIGHT,48','PRR_DHDR_HEIGHT,2912')
src=LOCAL/'recovery-20261216/afternoon/172827'
refs=OUT/'afternoon'
movie=src/'subset.mov'
sites=sorted(set(json.loads((LOCAL/'shutter-20261213/private/col-projected.json').read_text())[0]))
data=bytearray(struct.pack('<I'+'I'*len(sites),len(sites),*sites))
for i,raw,p in frames(movie,[10,1167,1868]):
    data.extend(p.astype('<f4').tobytes());data.extend(raw.tobytes())
report=dict(mock_decoder=True,originalSubsetSHA256=digest(movie),
    playerSHA256=digest(STAGE/'prr_play.c'),armSHA256=digest(WORK/'x2v_prr_play'))
with tempfile.TemporaryDirectory(dir=WORK)as td:
    d=Path(td)
    c=d/'state.c';c.write_text(seed+(HERE/'test_still.c').read_text())
    clip=d/'X2V_PRR_20261216_172827.mov';shutil.copyfile(movie,clip)
    for sanitizer in ('address,undefined','thread'):
        run=d/sanitizer;run.mkdir()
        subprocess.run(['clang','-std=c11','-O1','-g','-D_DARWIN_C_SOURCE','-DX2V_GALLERY_METADATA',
            '-DX2V_LOCAL_DPC','-fsanitize='+sanitizer,'-fno-sanitize-recover=all','-I',STAGE,c,
            *[STAGE/(n+'.c') for n in ('prr_movr','prr_view','oem_spotmap','hdr_frame','publish')],
            '-o',d/'probe'],check=True)
        p=subprocess.run([d/'probe',clip.name,run,refs,run/'hdr'],cwd=d,input=data,capture_output=True,timeout=30)
        if p.returncode:print(p.stderr.decode()[:2200],flush=True);p.check_returncode()
        report[sanitizer]=p.stdout.decode().strip()
        v=json.loads((run/'hdr/ready.json').read_text())
        assert v['source']==clip.name and v['generation']>0 and v['frameIndex']==0
        assert len(list((run/'hdr').glob('*.ppm')))==0
        assert len(json.dumps(v))<1024
        print(sanitizer,report[sanitizer],flush=True)
(WORK/'state.json').write_text(json.dumps(report,indent=2)+'\n')
