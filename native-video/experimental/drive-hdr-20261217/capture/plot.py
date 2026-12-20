"""Diagnostic plot of measured movement and injected storage stalls; no synthetic image frames."""
import json
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
root=Path(__file__).resolve().parents[4]/'local-verification/drive-hdr-20261217'
case=root/'incident-082224'
m=json.loads((case/'motion.json').read_text())[:60]
r=json.loads((root/'capture/replay.json').read_text())
f=FontProperties(fname='/System/Library/Fonts/STHeiti Medium.ttc')
fig=plt.figure(figsize=(13.2,6.25),facecolor='#f7f7f3')
ink='#182225';muted='#4b5b62';red='#b93c29';green='#096b63';hair='#d7dedc'
def note(x,y,s,col=ink,z=14):fig.text(x,y,s,fontproperties=f,fontsize=z,color=col)
note(.058,.9,'082224   /   开头约 0.40 秒出现一次明显跳变',ink,22)
note(.058,.83,'30p   ·   相机收到 553 帧，成片 544 帧，少 9 帧（0.30 秒）',muted,14)
g=fig.add_axes([.061,.24,.43,.41])
h=fig.add_axes([.59,.24,.34,.41])
for a in (g,h):
    for sp in a.spines.values():sp.set_visible(False)
    a.set_facecolor('none')
    a.tick_params(axis='both',length=0,color=hair,labelsize=11,labelcolor=muted,pad=9)
    a.set_axisbelow(True)
note(.058,.712,'原片  /  前两秒的相邻画面差异',ink,16)
note(.553,.712,'电脑模拟  /  停写 619 ms 引起的等待',ink,16)
x=[e['seconds'] for e in m]
y=[e['diff'] for e in m]
g.set(xticks=[0,.4,.8,1.2,1.6,2],xlim=(0,2.03),yticks=[0,4,8,12],ylim=(0,14))
g.grid(axis='y',color=hair)
g.plot(x,y,lw=2,c=green);g.fill_between(x,y,color=green,alpha=.055)
g.axvline(.4,ls='--',lw=1,color=red)
g.scatter([.4],[y[11]],s=55,color=red,zorder=4)
g.text(.46,12,'第 12 → 13 帧',color=red,fontproperties=f,fontsize=13,va='center')
rows=[r['control']]+r['tests'][1:5]
h.set(xlim=(0,545),yticks=range(5),yticklabels=['D2  32','64','96','112','128'],ylim=(4.55,-.55),xticks=[0,100,200,300,400,500])
h.grid(axis='x',color=hair)
for i,row in enumerate(rows):
    val=row['wait_ms']
    h.barh(i,val,height=.56,color=red if not i else green)
    h.text(val+8,i,f'{val:.0f} ms',color=red if not i else green,va='center',size=12)
note(.059,.097,'横轴为成片秒数，纵轴为绿通道平均绝对差。',muted,11)
note(.553,.097,'容量单位 MiB。0 仅表示本次缓冲未阻塞，不代表真机零丢帧。',muted,11)
fig.savefig(case/'summary.png',dpi=125)
