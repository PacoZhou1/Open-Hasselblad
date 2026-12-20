"""Contact sheet of actual host player RGB buffers. Does not edit source media."""
import json
from PIL import Image, ImageDraw, ImageFont

from candidate import OUT, PLAYER, HERE, check, h, modified
from display_audit import BASE, PRIV, read
from verify_player import compile_player, colour_lights
from verify_repair import camera_meta


def main():
    src=OUT/'player/src'
    check((src/'prr_view.c').read_text()==modified() and
          h((src/'display_shoulder.h').read_bytes())==h((HERE/'display_shoulder.h').read_bytes()),'build first')
    legacy=compile_player('visual13b',PLAYER/'src')
    new=compile_player('visualCandidate',src)
    generic=compile_player('visualScalar',src,True)
    lights=colour_lights(legacy,new,generic)
    check(lights==json.loads((OUT/'playback.json').read_text())['lights'],'stale colour results')
    exp=BASE/'video-tools-20261110/exposure'
    rows=[
        (PRIV/'X2V_PRR_20261213_074736.mov','12 月 13 日实拍   /   有余量却显示纯白的面积  7.07% → 0%'),
        (exp/'a400_plus2/first.mov','A 档  ISO 400  +2 EV   /   有余量却显示纯白的面积  9.62% → 0%'),
        (exp/'m6400/first.mov','M 档  ISO 6400   /   四相位都近顶的区域  255,214,255 → 255,255,255'),
    ]
    font='/System/Library/Fonts/Hiragino Sans GB.ttc'
    title=ImageFont.truetype(font,23)
    label=ImageFont.truetype(font,17)
    sub=ImageFont.truetype(font,15)
    w,hg=416,312
    im=Image.new('RGB',(892,80+len(rows)*(hg+52)+133),'#f5f5f4')
    draw=ImageDraw.Draw(im)
    draw.text((20,12),'ProRes RAW    /    同一帧，两种机内回放曲线',font=title,fill='#202426')
    for idx,head in enumerate(('13b  基线','候选  高光过渡与白点保护')):
        draw.text((20+436*idx,50),head,font=label,fill='#26524c')
    y=80
    for file,desc in rows:
        raw,_,_=read(file)
        m=camera_meta(file)
        for idx,view in enumerate((legacy,new)):
            rgb=Image.fromarray(view(raw,m))
            im.paste(rgb.resize((w,hg),Image.Resampling.LANCZOS),(20+436*idx,y))
        draw.text((20,y+hg+8),desc,font=label,fill='#202426')
        y+=hg+52
    draw.text((20,y),'合成反例   /   仅最后一块的 R、G1、G2、B 同时饱和，其他彩灯不应变白',font=label,fill='#202426')
    for i,key in enumerate(['red','blue','yellow','cyan','green','all_clipped']):
        rgb=lights['unity_wb_2x_gain'][key]
        x=20+i*144
        draw.rectangle((x,y+34,x+131,y+93),fill=tuple(rgb),outline='#c1c4c4')
        draw.text((x,y+97),', '.join(str(v) for v in rgb),font=sub,fill='#234442')
    im.save(OUT/'highlights.png')


if __name__=='__main__':
    main()
