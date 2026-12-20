"""GL330 vertex and fragment programs from the two local QSB packages.
Test B5-native dual PPMs as RGB8 textures into a real RGB10_A2 framebuffer."""
import ctypes as C
import os
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np
from b5_panel import HERE,ROOT,OUT

sys.path.insert(0,str(HERE.parent))
from photo_bridge import QSB,read_luts,ref,lookup,sha
from shader_parity import shader


def ppm(path):
    b=path.read_bytes()
    header=b'P6\n972 728\n255\n'
    assert b.startswith(header),b[:18]
    return np.frombuffer(b[len(header):],dtype='u1').reshape(728,972,3)


def build(tmp):
    # Adapt only the host VAO/texture upload; no edits to the OEM programs.
    code=(HERE.parent/'render.c').read_text()
    code=code.replace('start(const char *fragment)','start(const char *fragment,const char *vert)')
    code=code[:code.index('    const char *vert=')]+code[code.index('    GLuint v=shader'):]
    code=code.replace('glDisable(GL_DITHER);','''glDisable(GL_DITHER);
    GLfloat vertices[]={-1,-1,0,1,0,0, 3,-1,0,1,2,0, -1,3,0,1,0,2};
    const GLfloat identity[]={1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1};
    GLuint vbo;
    glGenBuffers(1,&vbo);
    glBindBuffer(GL_ARRAY_BUFFER,vbo);
    glBufferData(GL_ARRAY_BUFFER,sizeof(vertices),vertices,GL_STATIC_DRAW);
    glEnableVertexAttribArray(0);
    glEnableVertexAttribArray(1);
    glVertexAttribPointer(0,4,GL_FLOAT,GL_FALSE,24,0);
    glVertexAttribPointer(1,2,GL_FLOAT,GL_FALSE,24,(const void *)16);
    glUniformMatrix4fv(glGetUniformLocation(program,"ubuf.qt_Matrix"),1,GL_FALSE,identity);
    ''')
    code=code.replace('GL_RGBA32F,w,h','GL_RGB10_A2,w,h')
    code=code.replace('GL_RGB32F,w,h,0,GL_RGB,GL_FLOAT,i?gain:base',
                      'GL_RGB8,w,h,0,GL_RGB,GL_UNSIGNED_BYTE,i?gain:base')
    path=tmp/'nativepair.c';path.write_text(code)
    lib=tmp/'nativepair.dylib'
    subprocess.run(['clang','-std=c11','-O2','-Wall','-Werror','-dynamiclib',
                    '-framework','OpenGL',path,'-o',lib],check=True,env=dict(os.environ,TMPDIR=str(tmp)))
    gl=C.CDLL(str(lib))
    gl.start.argtypes=[C.c_char_p,C.c_char_p]
    gl.start.restype=C.c_char_p
    gl.finish.restype=None
    gl.render.argtypes=[C.c_int,C.c_int,C.c_void_p,C.c_void_p,C.c_void_p,
                        C.c_float,C.c_float,C.c_int,C.c_int,C.c_void_p]
    return gl


def main():
    v=QSB.with_name('photo.vert.qsb')
    src=OUT.parents[1]/'audit-play/hdr-output'
    tables,metadata=read_luts()
    lut=tables['mp_pb_hdr'][1]
    report=dict(scope='Mac offline GL330 retaining OEM programs. P3 + gain from the B5 sidecar; representative headroom 2 and display LUT reference 180, not live telemetry.',
                lut=metadata['mp_pb_hdr']['sha256'],vertex=sha(v),fragment=sha(QSB),
                dimensions=[972,728],samples=[],framebuffer='RGB10_A2',inputs='2x RGB8')
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as t:
        gl=build(Path(t))
        renderer=gl.start(shader(QSB,b'330'),shader(v,b'330'))
        assert renderer
        report['renderer']=renderer.decode()
        try:
            for name,count in [('roomnew',3),('afternoon',9)]:
                d=src/name
                for serial in range(1,count+1):
                    meta=json.loads((d/('ready-%d.json'%serial)).read_text())
                    assert meta['serial']==serial and meta['hdrReady']
                    a=ppm(d/meta['base'])
                    g=ppm(d/meta['gain'])
                    out=np.zeros(a.shape,dtype='f4')
                    err=gl.render(972,728,a.ctypes.data,g.ctypes.data,lut.ctypes.data,2,4,1,8,out.ctypes.data)
                    assert err==0 and np.isfinite(out).all()
                    codes=out*1023
                    assert abs(codes-np.rint(codes)).max()<.001
                    ideal=lookup(ref(a/255.,g/255.,2.),lut)
                    diff=abs(codes-ideal*1023)
                    assert diff.max()<2.,diff.max()
                    report['samples'].append(dict(take=name,serial=serial,frame=meta['frameIndex'],
                        base=sha(d/meta['base']),gain=sha(d/meta['gain']),
                        max_code_error=round(float(diff.max()),6),
                        p99_code_error=round(float(np.percentile(diff,99)),6)))
                    print(name,serial,'worst',round(float(diff.max()),3),flush=True)
        finally:
            gl.finish()
    (OUT/'native-pair-gpu.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
