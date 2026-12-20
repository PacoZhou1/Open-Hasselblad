"""Select the filtering band independently of the recorded ISO metadata."""
from pathlib import Path
from supplement import map_install
from cached import OUT,compile_case,one
from extra import prepare

def patch(base,out,fps):
    map_install(base,out,fps)
    hdr=out/'fused_nr.h'
    code=hdr.read_text()
    code=one(code,'static unsigned nr_seen,','static unsigned nr_floor_count,nr_band_min,nr_band_max;\nstatic unsigned nr_seen,')
    code=one(code,'nr_id_count=nr_first=', 'nr_floor_count=nr_band_max=0; nr_band_min=0xffffffffu;\n    nr_id_count=nr_first=')
    code=one(code,'    x2v_frame_nr=x2v_nr_curve(iso,black);','''    unsigned band=x2v_choose_nr_band(iso,ae[1]);
    x2v_frame_nr=x2v_nr_curve(band,black);''')
    code=one(code,'    nr_seen++;','''    if(x2v_frame_nr.iso){
        if(iso<band)nr_floor_count++;
        if(band<nr_band_min)nr_band_min=band;
        if(band>nr_band_max)nr_band_max=band;
    }
    nr_seen++;''')
    code=one(code,'repaired=%u deps=%u\\n",','repaired=%u deps=%u band=%u:%u floor=%u\\n",')
    code=one(code,'nr_max,nr_fixes,nr_deps);',
        'nr_max,nr_fixes,nr_deps,nr_band_max?nr_band_min:0,nr_band_max,nr_floor_count);')
    code=one(code,'static void nr_pick(float black){','#include "band.h"\nstatic void nr_pick(float black){')
    hdr.write_text(code)
    (out/'band.h').write_bytes((Path(__file__).parent/'band.h').read_bytes())
if __name__=='__main__':
    for fps in [30,25,24]:
        compile_case(fps,'guided',patch)
        prepare('guided'+str(fps),fps,OUT/'guided'/str(fps))
