"""Generate a separate diagnostic using the producer-side five-tap DPC."""
import shutil
def configure_shadow(text,d,base,one,lower):
    text=one(text,'#include "body_map.h"','#include "body_map.h"\n#include "shadow.h"')
    text=one(text,'x2v_local_load(dpc_sites,','shadow_load(dpc_sites,')
    for name in ('row_dpc.h','dependents.h'):
        shutil.copyfile(base/name,d/name)
    s=(base/'input_dpc.h').read_text()
    s=one(s,'''        if(v<g50_value(hi,m)+X2V_DPC_EXCESS)continue;
        if(v<g50_value(g50_larger(g50_larger(ul,ur),g50_larger(dl,dr)),m)+X2V_DPC_EXCESS)continue;''',
          '''        if(v<g50_value(hi,m)+1024u)continue;
        unsigned diag=g50_larger(g50_larger(ul,ur),g50_larger(dl,dr));
        if(!shadow_accept(sites[i],v,g50_value(g50_larger(hi,diag),m),x2v_frame_nr.iso))continue;''')
    if not lower:
        s=one(s,'if(!shadow_accept(sites[i],v,g50_value(g50_larger(hi,diag),m),x2v_frame_nr.iso))',
              'if(v<g50_value(g50_larger(hi,diag),m)+X2V_DPC_EXCESS)')
    s=independent(s,one)
    (d/'input_dpc.h').write_text(s)
    return text

def independent(s,one):
    """Only the two original blue phases can contaminate a vertical reference.
    All comparisons still use the preprocessed same-colour source values."""
    anchor='        unsigned t=g50_sample'
    s=one(s,anchor,'''        int top=(x&1)&&u&&y>=4 ? 4 : 2;
        int bot=(x&1)&&d&&y+4<2912 ? 4 : 2;
        if(top==4)u=0;
        if(bot==4)d=0;
'''+anchor)
    start=s.index(anchor)
    end=s.index('        v=g50_value',start)
    patch=s[start:end]
    assert patch.count('p-7936')==patch.count('p+7936')==6
    patch=patch.replace('p-7936','p-3968*top').replace('p+7936','p+3968*bot')
    patch=patch.replace(',y-2,',',y-top,').replace(',y+2,',',y+bot,')
    s=s[:start]+patch+s[end:]
    return one(s,'        plan[i].value=dx<dy?', '''        if(top!=bot){
            unsigned vert=(t*bot+b*top+3u)/6u;
            unsigned hor=(l+r+1u)/2u;
            plan[i].value=3u*dx<2u*dy?hor:2u*dy<3u*dx?vert:(hor+vert+1u)/2u;
        }else plan[i].value=dx<dy?''')

def progressive(d,rate,one):
    """Keep separate from both the unchanged and binary-threshold controls."""
    import pathlib
    shutil.copyfile(pathlib.Path(__file__).with_name('progressive.h'),d/'progressive.h')
    raster=rate in (24,25)
    p=d/('raster_plan.h' if raster else 'input_dpc.h')
    text=p.read_text()
    value='*p' if raster else 'v'
    high='hi' if raster else 'g50_value(g50_larger(hi,diag),m)'
    iso='x2v_frame_nr.iso' if rate==50 else 'shadow_frame_iso'
    text=one(text,'+1024u)continue;','+512u)continue;')
    text=one(text,f'if(!shadow_accept(sites[i],{value},{high},{iso}))continue;',
             f'unsigned weight=soft_weight(sites[i],{value},{high},{iso});\n        if(!weight)continue;')
    text=one(text,'        plan[i].armed=1;',f'''        plan[i].value=soft_apply({value},plan[i].value,weight);
        plan[i].armed=plan[i].value!={value};''')
    p.write_text('#include "progressive.h"\n'+text)
