            // Keep D2 exactly on its archived processing path. The same CFA
            // guard and same colour ratios feed all the highlight curves.
            float before[3]={rgb[0],rgb[1],rgb[2]};
            dr_shoulder_scalar(before,empty,1);
            float p=fmaxf(before[0],fmaxf(before[1],before[2]));
            float lum=.2126f*before[0]+.7152f*before[1]+.0722f*before[2];
            float scale[4]={1.f,1.f,1.f,1.f};
            // Preserve *colourful* shadow objects too, using the luminance
            // threshold along that RGB ray; no global or frame-dependent gain.
            if (p>.20f && lum>.18f) {
                const float k=fmaxf(.20f,.18f*p/lum);
                if(p>k && k<1.f) {
                    float f=fminf(65536.f,65536.f*((p-k)/(1.f-k)));
                    int i=f<65536.f?(int)f:65535;
                    float blend=f-i;
                    for(int c=0;c<3;c++) {
                        float t0=bank[3*i+c], t1=bank[3*i+c+3];
                        float val=k+(1.f-k)*(t0+(t1-t0)*blend);
                        scale[c+1]=fminf(1.f,val/p);
                    }
                }
            }
            int a0=0,prev=0;
            for(int j=0;j<4;j++){
                const float r=signal709(before[0]*scale[j]);
                const float g=signal709(before[1]*scale[j]);
                const float b=signal709(before[2]*scale[j]);
                const float yy=.2126f*r+.7152f*g+.0722f*b;
                const int code=(int)lrintf(64.f+876.f*yy);
                if(j==0)a0=code;
                else{
                    int delta=a0-code;
                    if(delta<0||delta>876 || code>prev)return -2;
                    const int bin=lum<=.18f?0:p<=.20f?1:top<1.f?2:3;
                    if(bin<2 && delta)return -3;
                    metrics[((j-1)*4+bin)*877+delta]++;
                }
                prev=code;
                dst[(size_t)j*PLANE+(y+row)*W+x+col]=(uint16_t)code;
                u[j]+=b-yy;v[j]+=r-yy;
            }
        }
        for(int j=0;j<4;j++) {
            size_t pos=(size_t)j*PLANE+W*H+(y/2)*(W/2)+x/2;
            dst[pos]=(uint16_t)lrintf(512.f+u[j]*(112.f/.9278f));
            dst[pos+W*H/4]=(uint16_t)lrintf(512.f+v[j]*(112.f/.7874f));
        }
    }
    return (int)fixed;
}
