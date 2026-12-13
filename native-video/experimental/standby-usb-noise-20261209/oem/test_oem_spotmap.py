#!/usr/bin/env python3
"""Audit C against private real slices and raw dark frames. Writes only a local temporary sparse fixture."""
import ctypes as c
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import numpy as np
import tifffile
from audit_oem_map import FPN_W, N_BLOCKS, VIDEO_H, VIDEO_W, decode_col_slice, project

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CASE = ROOT / "local-verification/video-standby-usb-noise-20261209"
FPN = 5064904
STEP = 98176
PFN = c.POINTER
DIR = 23528


class Patch(c.Structure):
    _fields_ = [("value", c.c_uint16), ("armed", c.c_uint8)]


def compile_library(d):
    p = d / "spotmap.so"
    subprocess.run(["clang","-shared","-O2","-Werror","-Wall","-Wextra","-fsanitize=undefined","-fsanitize-trap=undefined",
        str(HERE / "oem_spotmap.c"),"-o",str(p)],check=True)
    lib = c.CDLL(str(p))
    lib.x2v_dpc_read_col.argtypes = [c.c_void_p, PFN(c.c_uint32), c.c_size_t, PFN(c.c_size_t)]
    lib.x2v_dpc_repair.argtypes = [PFN(c.c_uint16),c.c_size_t,c.c_size_t,PFN(c.c_uint32),c.c_size_t,PFN(Patch),PFN(c.c_size_t)]
    return lib


def synthetic_fixture(path):
    # Missing block tails are deliberately zero in this test file. Real device
    # does not need to build or transfer a large temporary file.
    selected=set()
    with path.open("wb") as f:
        f.truncate(FPN + N_BLOCKS*STEP)
        f.seek(0x50); f.write(struct.pack("<I",4))
        f.seek(0xac); f.write(struct.pack("<IQ",1,DIR))
        f.seek(DIR); f.write(struct.pack("<4I2Q",0,FPN_W,8842,23560,FPN,FPN+N_BLOCKS*STEP))
        for read in sorted((CASE/"oem-private").glob("col-block-*-spot-tail.bin")):
            i=int(read.name.split("-")[2])
            b=read.read_bytes()
            f.seek(FPN+i*STEP+94080)
            f.write(b)
            selected.update({v[0]+v[1]*VIDEO_W for x,y in decode_col_slice(b,i)[0] if (v:=project(x,y))})
    assert len(selected)>100
    return sorted(selected)


def load(lib, p, capacity=32768):
    libc=c.CDLL(None)
    libc.fopen.argtypes=[c.c_char_p,c.c_char_p]
    libc.fopen.restype=c.c_void_p
    libc.fclose.argtypes=[c.c_void_p]
    f=libc.fopen(bytes(p),b"rb")
    if not f:
        raise OSError(p)
    n=c.c_size_t()
    buf=(c.c_uint32*capacity)()
    try:
        status=lib.x2v_dpc_read_col(f,buf,capacity,c.byref(n))
    finally:
        libc.fclose(f)
    return status, list(buf[:n.value])


def change(lib,a,sites):
    b=a.copy()
    n=c.c_size_t()
    coords=(c.c_uint32*len(sites))(*sites)
    scratch=(Patch*len(sites))()
    rc=lib.x2v_dpc_repair(b.ctypes.data_as(PFN(c.c_uint16)),b.shape[1],b.size,
                          coords,len(sites),scratch,c.byref(n))
    assert len(np.flatnonzero(b!=a)) == n.value
    return rc, b, set(np.flatnonzero(b!=a).tolist())


def main():
    with tempfile.TemporaryDirectory() as name:
        d=Path(name)
        lib=compile_library(d)
        p=d/"mixed-still-col"
        sites=synthetic_fixture(p)
        assert load(lib,p)==(0,sites)
        assert load(lib,p,capacity=1)==(-1,[])
        with p.open("r+b") as f:
            f.seek(FPN+94080); prefix=f.read(2); f.seek(FPN+94080); f.write(b"\xff\xff")
        assert load(lib,p)==(-1,[])
        with p.open("r+b") as f:
            f.seek(FPN+94080); f.write(prefix)
        assert load(lib,p)==(0, sites)
        # Valid marker on sharp edge must not change; near-boundary and duplicate
        # site rejection must leave even an earlier valid hot sample unchanged.
        lin=np.zeros((VIDEO_H,VIDEO_W),np.uint16)
        hot=10*VIDEO_W+10; edge=10*VIDEO_W+20
        lin[10,10]=4096; lin[10,20]=4096; lin[10,22]=4096
        assert change(lib,lin,[hot,edge])[2]=={hot}
        for bad in ([hot,hot],[hot,VIDEO_H*VIDEO_W],[edge,hot]):
            retval,_,changed=change(lib,lin,bad)
            assert retval==-1 and not changed
        dark=sorted((ROOT/"native-video/outputs/source-isolated-212801/dng-sample-readback").glob("*.dng"))
        assert len(dark)==2
        holdout={x+y*VIDEO_W for r in json.loads((CASE/"archived-dark-cross-check.json").read_text())["red_examples"]
                 for x,y in [r["recorded_xy"]]}
        before_after=[]
        for f in dark:
            a=tifffile.imread(f)[32:32+VIDEO_H,16:16+VIDEO_W].copy()
            assert a.shape==(VIDEO_H,VIDEO_W) and a.dtype==np.uint16
            rc,b,changed=change(lib,a,sites)
            assert rc==0 and changed<=set(sites) and len(changed & holdout)==6
            before_after.append({"factory_matched_dark_holdout_changed":len(changed&holdout),
                "all_changed_samples":len(changed),"unmapped_pixels_bit_identical":True})
        print(json.dumps({"scope":"offline C; 46 actual tails in sparse synthetic container (all other tails zeroed)",
                          "input_sites":len(sites),"dark_frames":before_after,"gates":"pass"},indent=2))


if __name__=="__main__":
    main()
