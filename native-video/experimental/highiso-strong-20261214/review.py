"""Build local evidence from measured files. No network or synthetic imagery."""
from spatial import OUT,REGIONS,metrics,cv2
def compose():
    labels={'photo':'原厂 JPEG','roomref':'14h · 原画质','roomnew':'候选 · 分档降噪'}
    def scores(name):
        crop=cv2.imread(str(OUT/(name+'-p0.png')))
        return metrics(crop[:,:,::-1])
    measurements=[scores(name) for name in [*labels,'post/roomnew']]
    numbers=[format(v['chroma_hf'],'.2f') for v in measurements]
    headers=['同尺寸缩图','黑椅背 · 暗部','地板 · 中间调','藤椅 · 细节与伪色','天花板 · 平整暗面','窗框 · 木纹']
    doc=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>X2V · ISO 6400 对照</title><style>
*{box-sizing:border-box}body{background:#17181a;color:#f7f7f8;max-width:1430px;margin:auto;padding:36px 4vw;font:16px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}
h1{font-size:clamp(26px,3vw,40px);font-weight:600;letter-spacing:-1px;line-height:1.22;margin:9px 0}h2{font-size:19px;margin:28px 0 10px}header{border-bottom:1px solid #464749;padding:0 0 16px}
small,aside{color:#abaeb4}p{margin:.4em 0}strong{color:#d7dfbd;font-weight:500}
nav{display:flex;align-items:center;background:#17181a;position:sticky;top:0;padding:10px 0;z-index:2;flex-wrap:wrap;gap:8px}
button,select{font:inherit;border:1px solid #55585e;background:#26282b;color:white;padding:6px 15px;border-radius:6px}button{cursor:pointer}button[aria-pressed=true]{background:#eff0ec;color:#0e0f11}
.cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.frame{height:260px;overflow:hidden;background:#101112;display:flex;align-items:center;justify-content:center;touch-action:pan-y}
.frame img{flex:none;display:block}.overview img{width:100%;height:auto;object-fit:cover;cursor:zoom-in}
figcaption{font-size:14px;color:#d5d7d9;margin-bottom:6px}figure{margin:0}
#large{max-width:99vw;max-height:96vh;background:#111;color:white;overflow:auto;padding:0;border:0}#large img{display:block;width:auto}#large button{position:sticky;top:8px;left:10px}
a{color:#d7dfbd}summary{cursor:pointer}details{margin-top:28px;border-top:1px solid #464749;padding:18px 0}
@media(max-width:740px){.cols{grid-template-columns:1fr}.frame{height:200px}body{padding:20px 14px}nav{position:static}}
</style><header><small>HASSELBLAD X2D II 100C　/　28 mm　/　2026.12.14</small>
<h1>ISO 6400 · 暗部与细节</h1><p>同一机位，M 档 f/16、1/100 秒。对照照片为 B0004389.JPG。</p>
<p>黑椅背的高频色差指标：原厂 <strong>{jpeg}</strong>　14h <strong>{before}</strong>　机内候选 <strong>{after}</strong>　机内候选＋后期 <strong>{post}</strong>。数值越小，细碎色斑越少。</p></header>
<nav><span>局部图</span><button onclick="size(1)" aria-pressed="true">1:1</button><button onclick="size(2)">2×</button><button onclick="size(3)">3×</button><button onclick="lift(this)" aria-pressed="false">提亮暗部</button><button onclick="chroma(this)" aria-pressed="false">右栏加后期色噪节点</button><small>点击全图查看 3888 × 2912 版本</small></nav>''']
    for i,h in enumerate(headers):
        doc.append('<section><h2>'+h+'</h2><div class="cols">')
        for tag,label in labels.items():
            doc.append('<figure><figcaption>'+label+'</figcaption>')
            if i==0:
                doc.append(f'<div class="overview"><a href="{tag}.png" target="_blank"><img alt="{label}" src="{tag}-thumb.png"></a></div>')
            else:
                tagname=tag+'-p'+str(i-1)
                w,hh=list(REGIONS.values())[i-1][2:]
                doc.append(f'<div class="frame"><img alt="{label} {h}" data-w="{w}" data-h="{hh}" src="{tagname}.png"></div>')
            doc.append('</figure>')
        doc.append('</div></section>')
    doc.append('''<details open><summary>对照方法与限制</summary>
<p>原厂 JPEG 缩到视频大小。两段视频都用同一 Bayer 解码和显示算法，各用素材自身的白平衡、颜色矩阵及增益，取第 3 帧。局部图仅匹配中心，保留原生像素。默认无额外锐化和后期降噪。打开色噪节点后只替换右栏局部图，使用同一候选帧在电脑上运行 DCTL 的结果；没有改动相机或原片。</p>
<p>过窗的光线、时间、取景对焦和原厂色调曲线略有差异。黑椅背区域的亮度中值约为 28、28、27，其他区域未强行拉齐。提亮是全组同时按屏幕码值放大 2 倍，仅供看颗粒。未标定的高频色差指标是局部色度高通残差的稳健标准差，不等同于传感器读出噪声。</p>
<p>视频实际增益读数为 400，候选使用 1600 档的参数，拍摄 ISO 仍是 6400。这一对照不能替代暗场或真正高增益实拍。藤椅的彩边可能包含采样、解码和纹理共同影响。</p></details>
<script>
function size(k){document.querySelectorAll('.frame img').forEach(i=>{i.style.width=(i.dataset.w*k)+'px';i.style.height=(i.dataset.h*k)+'px';i.style.imageRendering=k>1?'pixelated':'auto'});document.querySelectorAll('nav button').forEach((b,i)=>{if(i<3)b.setAttribute('aria-pressed',i+1===k)})}
function lift(b){let on=b.getAttribute('aria-pressed')!='true';b.setAttribute('aria-pressed',on);document.querySelectorAll('.frame img').forEach(i=>i.style.filter=on?'brightness(2)':'none')}
function chroma(b){
 let on=b.getAttribute('aria-pressed')!='true';b.setAttribute('aria-pressed',on);
 document.querySelectorAll('.frame img').forEach(i=>{
   if(!i.dataset.orig)i.dataset.orig=i.getAttribute('src');
   if(!i.dataset.orig.startsWith('roomnew-'))return;
   i.src=(on?'post/':'')+i.dataset.orig;
   i.closest('figure').querySelector('figcaption').textContent=on?'候选 ＋ 后期色噪节点':'候选 · 分档降噪';
 });
}
size(1)
</script></html>''')
    text='\n'.join(doc)
    has_weave=(OUT.parent/'weave/index.html').is_file()
    if has_weave:
        text=text.replace('藤椅 · 细节与伪色</h2>',
            '藤椅 · 细节与伪色　<a href="../weave/index.html">看苹果原片与补行对照 ›</a></h2>',1)
    for variable,value in zip(['jpeg','before','after','post'],numbers):
        text=text.replace('{'+variable+'}',value)
    text=text.replace('28、28、27','、'.join(str(round(v['median_srgb'])) for v in measurements[:3]))
    assert all((OUT/'post'/f'roomnew-p{i}.png').exists() for i in range(len(REGIONS)))
    (OUT/'index.html').write_text(text)
    from html.parser import HTMLParser
    class Check(HTMLParser):
        count=0
        def handle_starttag(self,tag,attrs):
            for k,v in attrs:
                if k in ('src','href'):
                    assert (OUT/v).is_file(),v
                    self.count+=1
    check=Check();check.feed(text);assert check.count==21+int(has_weave)
    print(OUT/'index.html',check.count)
if __name__=='__main__':compose()
