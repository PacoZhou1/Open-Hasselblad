/* macOS offscreen harness; GLSL is read from the local resource, never shipped. */
#define GL_SILENCE_DEPRECATION
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl3.h>
#include <stdio.h>
#include <math.h>

static GLuint shader(GLenum type, const char *source) {
    GLuint s=glCreateShader(type); GLint ok;
    glShaderSource(s,1,&source,NULL);
    glCompileShader(s);
    glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if(!ok){
        char msg[2048];
        glGetShaderInfoLog(s,sizeof(msg),NULL,msg);
        fprintf(stderr,"GLSL: %s\n",msg);
        return 0;
    }
    return s;
}

static CGLContextObj ctx;
static GLuint program;

const char *start(const char *fragment) {
    CGLPixelFormatAttribute attrs[]={
        kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_GL4_Core,
        kCGLPFAAllowOfflineRenderers, (CGLPixelFormatAttribute)0
    };
    CGLPixelFormatObj fmt=NULL;
    GLint count;
    if(CGLChoosePixelFormat(attrs,&fmt,&count) || !fmt) return NULL;
    CGLError e=CGLCreateContext(fmt,NULL,&ctx);
    CGLReleasePixelFormat(fmt);
    if(e || CGLSetCurrentContext(ctx)) return NULL;
    const char *vert="#version 330\nout vec2 coord;void main(){"
        "coord=vec2((gl_VertexID<<1)&2,gl_VertexID&2);"
        "gl_Position=vec4(coord*2.-1.,0.,1.);}";
    GLuint v=shader(GL_VERTEX_SHADER,vert), f=shader(GL_FRAGMENT_SHADER,fragment);
    if(!v || !f) return NULL;
    program=glCreateProgram();
    glAttachShader(program,v);
    glAttachShader(program,f);
    glLinkProgram(program);
    glDeleteShader(v); glDeleteShader(f);
    GLint ok;
    glGetProgramiv(program,GL_LINK_STATUS,&ok);
    if(!ok) {
        char msg[2048];
        glGetProgramInfoLog(program,sizeof(msg),NULL,msg);
        fprintf(stderr,"link: %s\n",msg);
        return NULL;
    }
    GLuint vao;
    glGenVertexArrays(1,&vao);glBindVertexArray(vao);
    glUseProgram(program);
    glDisable(GL_DITHER);
    return (const char *)glGetString(GL_RENDERER);
}

#define LOC(str) glGetUniformLocation(program,str)
#define I(str,n) glUniform1i(LOC("ubuf." str),n)
#define F(str,n) glUniform1f(LOC("ubuf." str),n)
int render(int w,int h,const void *base,const float *gain,const float *lut,
           float stops,float cap,int mode,int packing,float *out) {
    GLuint tex[4],fbo;
    glGenTextures(4,tex);
    glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    for(int i=0;i<4;i++) {
        glActiveTexture(GL_TEXTURE0+i);
        GLenum target=i==2 ? GL_TEXTURE_3D : GL_TEXTURE_2D;
        glBindTexture(target,tex[i]);
        for(int f=0;f<2;f++)
            glTexParameteri(target,f?GL_TEXTURE_MIN_FILTER:GL_TEXTURE_MAG_FILTER,
                            i==2?GL_LINEAR:GL_NEAREST);
        glTexParameteri(target,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
        glTexParameteri(target,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
        if(i==2) {
            glTexParameteri(target,GL_TEXTURE_WRAP_R,GL_CLAMP_TO_EDGE);
            glTexImage3D(target,0,GL_RGB32F,28,28,28,0,GL_RGB,GL_FLOAT,lut);
        } else if(i==3) {
            glTexImage2D(target,0,GL_RGBA32F,w,h,0,GL_RGBA,GL_FLOAT,NULL);
            glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,target,tex[i],0);
        } else if(i==0 && packing==10){
            glTexImage2D(target,0,GL_RGB10_A2,w,h,0,GL_RGBA,
                         GL_UNSIGNED_INT_2_10_10_10_REV,base);
        } else if(i==0 && packing==8){
            glTexImage2D(target,0,GL_RGB8,w,h,0,GL_RGB,GL_UNSIGNED_BYTE,base);
        } else {
            glTexImage2D(target,0,GL_RGB32F,w,h,0,GL_RGB,GL_FLOAT,i?gain:base);
        }
    }
    if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE) return -1;
    glUniform1i(LOC("src"),0);
    glUniform1i(LOC("gainmap"),1);
    glUniform1i(LOC("lut"),2);
    glUniform1i(LOC("lut2"),2);
    F("qt_Opacity",1);I("overexpose",0);I("useGainmap",mode);
    F("weight",fminf(fmaxf(stops/cap,0),1));
    F("gainmapGamma",1);F("minimumGainmapValue",0);F("maximumGainmapValue",cap);
    F("baseGamma",2.2f);F("dispMaxCapLinear",exp2f(stops));
    F("epsilonBase",0);F("epsilonTarget",0);
    I("useLut",lut?1:0);I("useLut2",0);F("lutTexelWidth",1.f/28);
    glViewport(0,0,w,h);glDrawArrays(GL_TRIANGLES,0,3);
    glReadPixels(0,0,w,h,GL_RGB,GL_FLOAT,out);
    glDeleteFramebuffers(1,&fbo);
    glDeleteTextures(4,tex);
    return glGetError();
}

void finish(void) {
    glUseProgram(0);glDeleteProgram(program);
    CGLSetCurrentContext(NULL);CGLReleaseContext(ctx);
}
