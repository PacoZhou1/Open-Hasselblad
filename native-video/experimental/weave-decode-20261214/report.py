"""Read-only report on the same RGB crop before and after row reconstruction."""
from audit import D,TAGS
import json
def main():
    t=json.loads((D/'recover.json').read_text())
    h=json.loads((D/'holdouts.json').read_text())
    html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>X2V · 藤编伪色对照</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1350px;padding:32px 4vw 70px;background:#161719;color:#f3f4f4;font:16px/1.65 -apple-system,"PingFang SC",sans-serif}
h1{font-size:clamp(27px,3vw,42px);font-weight:550;line-height:1.25;margin:14px 0}
h2{font-size:20px;font-weight:550;margin:26px 0 10px}a,strong{color:#d9e5b7;font-weight:500}
small,aside{color:#b3b9bf}p{max-width:920px;margin:8px 0}select,button{color:inherit;background:#25272a;font:inherit;border:1px solid #51555b;border-radius:5px;padding:6px 13px}
nav{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:18px 0}button{cursor:pointer}
button[aria-pressed=true]{color:#17181a;background:#f4f5f6}
.cols{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}figure{margin:0;min-width:0}
figcaption{margin:0 0 6px;color:#e2e6eb;font-size:15px}.tile{display:grid;place-items:center;overflow:hidden;background:#101113;height:316px}
img{display:block;width:362px;grid-column:1;grid-row:1;min-width:0;max-width:none;justify-self:center}
.tile{grid-template-columns:100%;grid-template-rows:100%}
.zoom img{width:724px;image-rendering:pixelated}
table{border-collapse:collapse;width:min(100%,800px);font-variant-numeric:tabular-nums}th,td{border-bottom:1px solid #41454b;padding:7px 15px 7px 0;text-align:left}th{font-weight:500;color:#b3b9bf}
@media(max-width:920px){.cols{grid-template-columns:1fr}.tile{height:290px}body{padding:18px 4vw}nav{position:sticky;top:0;background:#161719;padding:8px 0;gap:5px}}
</style>
<a href="../comparison/index.html">‹ 高感对照</a>
<h1>藤编的彩边从哪来</h1>
<p>看中间和右边：同一帧、同一解码，只改变已经被录像程序替换的行。左边是苹果解码原片，供参考。<strong>右边是电脑模拟，尚未写入相机。</strong></p>
<nav>
<select id="take" aria-label="素材"><option value="roomnew">分档降噪</option><option value="roomref">14h 旧版</option><option value="roomfir">降噪旁路</option></select>
<select id="algo" aria-label="解码方法"><option value="mhc">MHC 解拜耳</option><option value="edge">对照页解拜耳</option><option value="linear">双线性解拜耳</option></select>
<button id="zoom" aria-pressed="false">放大 2×</button>
</nav><div class="cols">'''
    for n,title in enumerate(['苹果原生 · 原片','原片 · 现有补行','离线候选 · 方向保护']):
        html+=f'<figure><figcaption>{title}</figcaption><div class="tile"><img id="i{n}" alt="{title}"></div></figure>'
    html+='''</div><aside>30p · 第 3 帧，原片 3888 × 2912。显示 362 × 316 局部，窄屏只显示中央。苹果渲染的色彩和亮度与另两列不同。</aside>
<h2>同一段的 10 帧结果</h2>
<table><thead><tr><th>指标</th><th>原片</th><th>候选</th></tr></thead><tbody id="values"></tbody></table>
<p>细碎色差和颜色波动越低，说明局部的杂色越少，也可能误伤真色。亮度纹理用于检查是否把画面一起抹糊。它们没有真值，不能单独作为通过依据。</p>
<h2>交叉检查</h2>
<p>从原厂 1 亿像素照片构造已知颜色的藤编、彩色货架和独立测试条，另外遮住正常采到的像素检查重建误差。只凭现有录像不能恢复已经丢掉的传感器样点。</p>
<p>当前试验只覆盖 30p 的整行重建。24p、25p 有其他采样保留规则，不能照搬。</p>
<script>
const measurements=DATA;
const get=id=>document.getElementById(id);
function show(){
 const name=get("take").value, algo=get("algo").value;
 get("i0").src=name+"-apple-crop.png";get("i1").src=name+"-"+algo+"-crop.png";get("i2").src=name+"-bounded-"+algo+".png";
 const r=measurements[name].display;
 const keys=["original-"+algo,"bounded-"+algo];
 const labels=["细碎色差","亮度纹理","帧间颜色波动","帧间亮度波动"];
 const values=keys.map(k=>r[k].hf_colour_luma.concat([r[k].color_rms,r[k].brightness_rms]));
 get("values").innerHTML=labels.map((l,i)=>"<tr><td>"+l+"</td><td>"+values[0][i].toFixed(3)+"</td><td>"+values[1][i].toFixed(3)+"</td></tr>").join("");
}
get("take").onchange=get("algo").onchange=show;
get("zoom").onclick=()=>get("zoom").setAttribute("aria-pressed",document.body.classList.toggle("zoom"));
show()
</script></html>'''
    for tag in TAGS:
        for suffix in ('apple-crop','mhc-crop','edge-crop','linear-crop','bounded-mhc','bounded-edge','bounded-linear'):
            assert (D/(tag+'-'+suffix+'.png')).is_file()
    assert len(h['sine'])==104 and len(t['real'])==3
    blue=json.loads((D/'blue.json').read_text())
    star=json.loads((D/'star.json').read_text())
    assert blue['frames']==249 and star['frames']==103
    panels=['<h2>24p 和 25p · 单独的蓝点试验</h2><p>下面两组只改变原本需要补出的蓝点，其余原始采样逐值保留。均为 MHC 解码的局部图，顶部菜单只控制上方的 30p 对照。</p>']
    for tag,heading in [('teeth','24p · 镜头齿环'),('star','25p · 放射测试卡')]:
        panels.append(f'<h2>{heading}</h2><div class="cols">')
        for key,caption in [('original','原片'),('old','重算 · 原补法'),('new','重算 · 保留绿色')]:
            file=tag+'-'+key+'.png'
            assert (D/file).is_file()
            panels.append(f'<figure><figcaption>{caption}</figcaption><a href="{file}"><img style="width:100%;height:auto" src="{file}" alt="{heading} {caption}"></a></figure>')
        panels.append('</div>')
    panels.append('<p>24p 是 249 帧，跟随运动对齐后，局部颜色波动均值 3.79 → 3.13。25p 是 103 帧，中心彩边指标 8.33 → 6.11，亮度纹理 16.98 → 16.64。25p 未对齐的颜色波动 1.36 → 1.37，尚未证明能降低闪烁。</p>')
    (D/'index.html').write_text(html.replace('DATA',json.dumps(t['real'])).replace('</html>',''.join(panels)+'</html>'))
    print('27 crops; 5 recordings')
if __name__=='__main__':main()
