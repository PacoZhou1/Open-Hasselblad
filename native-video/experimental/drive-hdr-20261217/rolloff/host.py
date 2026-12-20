"""Offline X2V-specific reader. All writes stay under this experiment's output."""
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOCAL = ROOT/'local-verification'
OUT = LOCAL/'drive-hdr-20261217/rolloff'
AFTERNOON = LOCAL/'recovery-20261216/afternoon'
SRC = LOCAL/'recovery-20261216/player-detail/src'
DEC = LOCAL/'false-colour-20261110/decoder/ffmpeg'
SITES = LOCAL/'shutter-20261213/private/col-projected.json'
W,H = 3888,2912


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1<<20), b''):
            h.update(b)
    return h.hexdigest()


class Host:
    def __init__(self,film=False,full=False):
        OUT.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=OUT) as d:
            lib = Path(d)/'check.dylib'
            subprocess.run(['clang','-std=c11','-O3','-Wall','-Wextra','-Werror',
                            '-Wno-unused-parameter','-dynamiclib','-I',SRC,
                            HERE/('screen.c' if film else 'full.c' if full else 'check.c'),
                            SRC/'oem_spotmap.c','-o',lib],check=True,
                           env=dict(os.environ,TMPDIR=d,CLANG_MODULE_CACHE_PATH=d))
            self.lib = ct.CDLL(str(lib))
        v,i,f = ct.c_void_p,ct.c_int,ct.c_float
        for name,args in {'dctls':[i,v,f,i,v,v],'pairs':[i,v,v,v], 'guards':[i,v,v,v],
                          'scene':[v,v,v,i,i,v,v,i],'init_test':[]}.items():
            fn = getattr(self.lib,name)
            fn.argtypes,fn.restype = args, i if name=='scene' else None
        self.lib.init_test()
        if film:
            self.lib.screen.argtypes,self.lib.screen.restype = [i,v,v,v],None
        if full:
            self.lib.repair_full.argtypes,self.lib.repair_full.restype = [v,v,i],i
            self.lib.linear_full.argtypes,self.lib.linear_full.restype = [v,v,v,v,i],i
        self.sites = np.array(sorted(set(json.loads(SITES.read_text())[0])),dtype='u4')
        assert self.sites.size==5091 and self.sites[-1]<W*H

    def scene(self,raw,meta,step=4,guarded=True):
        assert step in (2,4) and raw.shape==(H,W) and raw.dtype==np.uint16
        assert meta.shape==(12,) and meta.dtype==np.float32 and meta.flags.c_contiguous
        tmp = raw.copy()
        flags = np.empty((H//step,W//step),'u1')
        linear = np.empty((*flags.shape,3),'f4')
        n = self.lib.scene(tmp.ctypes.data,meta.ctypes.data,self.sites.ctypes.data,self.sites.size,
                           step,linear.ctypes.data,flags.ctypes.data,guarded)
        if n<0 or not np.isfinite(linear).all(): raise ValueError('DPC or matrix')
        return linear,flags,n

    def dctls(self,a,h,enabled=True):
        x = np.ascontiguousarray(a,'f4')
        assert x.shape[-1]==3 and 0<=h<=4
        linear,hlg = np.empty_like(x),np.empty_like(x)
        self.lib.dctls(x.size//3,x.ctypes.data,h,enabled,linear.ctypes.data,hlg.ctypes.data)
        return linear,hlg

    def pairs(self,peaks):
        x = np.ascontiguousarray(peaks,'f4')
        a = np.empty((*x.shape,2),'f4')
        b = np.empty_like(a)
        self.lib.pairs(x.size,x.ctypes.data,a.ctypes.data,b.ctypes.data)
        return a,b


def index(tail):
    """X2V writer only: one sample per chunk, variable sizes, 64-bit offsets."""
    a,b = tail.rindex(b'co64'),tail.rindex(b'stsz')
    n = struct.unpack_from('>I',tail,a+8)[0]
    if not (0<n<=len(tail)//12 and struct.unpack_from('>II',tail,b+8)==(0,n)
            and tail[tail.rindex(b'stsd')+16:][:4]==b'aprn'):
        raise ValueError('expected X2V aprn/co64/stsz')
    return list(zip(struct.unpack_from(f'>{n}Q',tail,a+12),struct.unpack_from(f'>{n}I',tail,b+16)))


def movie_table(movie):
    with movie.open('rb') as f:
        f.seek(max(0,movie.stat().st_size-16*1024**2))
        return index(f.read())


def read_frames(movie,start=0,count=None,archive=False):
    """Sequential decode, no frame-rate conversion; start counts from zero."""
    table = movie_table(movie)
    end = len(table) if count is None else start+count
    if not (0<=start<end<=len(table)): raise ValueError('bad input interval')
    ids = list(range(len(table)))
    if archive:
        j = json.loads(movie.with_suffix('.json').read_text())
        ids = j['indices']
        assert j['source']=='X2V_PRR_20261216_'+movie.parent.name
        assert len(table)==90 and ids==list(range(ids[0],ids[0]+90)) and j['fps']==30
        source = index((movie.parent/'tail').read_bytes())
        assert [list(source[i]) for i in ids]==j['loc']
    cmd = [DEC,'-nostdin','-v','error','-xerror','-threads','4','-i',movie,
           '-frames:v',str(end),'-fps_mode','passthrough','-pix_fmt','bayer_rggb16le',
           '-f','rawvideo','-y','/dev/fd/1']
    with movie.open('rb') as f, subprocess.Popen(cmd,stdout=subprocess.PIPE) as ff:
        try:
            for k,(offset,length) in enumerate(table[:end]):
                if not (offset>=0 and 76<=length<=64*1024**2 and offset+length<=movie.stat().st_size):
                    raise ValueError('invalid X2V packet extent')
                f.seek(offset)
                packet = f.read(length if archive else 76)
                if archive:
                    assert length==j['loc'][k][1] and hashlib.sha256(packet).hexdigest()==j['sha256'][k]
                if (struct.unpack_from('>I4s',packet)!=(length,b'prrf') or
                    struct.unpack_from('>HH6sH',packet,16)!=(W,H,bytes(6),65279)):
                    raise ValueError('expected 3888x2912 X2V RGGB span 65279')
                m = np.asarray(struct.unpack_from('>12f',packet,28),'f4')
                if not (np.isfinite(m).all() and 0<m[0]<=32 and 0<m[1]<=32 and 0<m[-1]<=1024
                        and np.max(abs(m[2:11]))<=16 and abs(np.linalg.det(m[2:11].reshape(3,3)))>1e-9):
                    raise ValueError('invalid X2V WB, gain or matrix')
                raw = np.frombuffer(ff.stdout.read(W*H*2),'<u2').reshape(H,W)
                if k>=start: yield ids[k],raw,m
            if ff.stdout.read(1) or ff.wait(timeout=15)!=0: raise RuntimeError('decoder')
        finally:
            if ff.poll() is None: ff.kill()
