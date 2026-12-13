"""Local measurements: no personal map coordinates, video or OEM data in report."""
import ctypes as c
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from build_quality import HERE,ROOT,SRC,DPC,OUT
sys.path.insert(0,str(DPC/'oem'))
import read_raw_pairs as rr
from audit_oem_map import project, decode_zoom_prefix

def run():
    with tempfile.TemporaryDirectory() as td:
        lib=Path(td)/'test.so'
        subprocess.run(['cc','-O2','-std=c11','-Wall','-Wextra','-Werror','-fPIC','-shared','-DX2V_GALLERY_METADATA',
            '-I',SRC,'-I',DPC/'oem',HERE/'test_spots.c',SRC/'prr_view.c',DPC/'oem/oem_spotmap.c',
            '-o',lib],check=True)
        q=c.CDLL(str(lib))
        q.test_pv.argtypes=[c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
        q.test_rgb.argtypes=[c.c_void_p,c.c_void_p,c.c_size_t]
        points=decode_zoom_prefix((rr.DATA/'oem-private/imx861lvbpc_zoom.json.first64k').read_bytes())
        sites=np.array(sorted({xy[1]*3888+xy[0] for k in points if (xy:=project(*k))}),dtype=np.uint32)
        print('Partial OEM zoom map (not full col file):',len(sites))
        results={}
        for f in sorted((rr.LOCAL/'incident-20261110').glob('*/?1600/*.nv12')):
            raw=np.fromfile(f,np.uint8).reshape(-1,1536)
            if len(raw)!=1456: continue
            out=raw.copy()
            k=q.test_pv(out.ctypes.data,out.nbytes,sites.ctypes.data,len(sites))
            assert np.array_equal(out[:,1300:],raw[:,1300:]) and np.array_equal(out[1455],raw[1455])
            peaks=[]
            for ph,x,y,_ in rr.anchors():
                if ph not in ('R','B'): continue
                px,py=(x+16)//3,(y+14)//3
                orig=raw[py,px:px+2].max()
                if orig>=55: peaks.append((int(orig),int(out[py,px:px+2].max())))
            results[str(f.relative_to(rr.LOCAL/'incident-20261110'))]=[k,int((out!=raw).sum()),peaks]
        print('Preview (peaks,bytes,bright R/B luma before→after)',[(k,v[:2]) for k,v in results.items() if 'before' in k])
        print('Dark:',results.get('exposure-reference-full/a1600/before.nv12'))
        rgb={}
        for f in [*(rr.DATA/'device-dpc/decoded').glob('*.first-samples.mov'),OUT/'real8.mov']:
            if not f.exists():continue
            with subprocess.Popen([rr.DEC,'-v','error','-i',f,'-frames:v','6','-pix_fmt','bayer_rggb16le',
                    '-f','rawvideo','-y','/dev/fd/1'],stdout=subprocess.PIPE) as p:
                rgb[f.name]=[]
                for i in range(6):
                    a=np.frombuffer(p.stdout.read(3888*2912*2),'<u2').copy()
                    assert a.size==3888*2912
                    rgb[f.name].append(q.test_rgb(a.ctypes.data,sites.ctypes.data,len(sites)))
                assert p.wait()==0
        print('Display-only repairs, input unchanged and RGB difference from full repair <=1',rgb)
        (OUT/'spots-report.json').write_text(json.dumps(dict(preview=results,rgb=rgb,partial_sites=len(sites)),indent=2))

if __name__=='__main__':run()
