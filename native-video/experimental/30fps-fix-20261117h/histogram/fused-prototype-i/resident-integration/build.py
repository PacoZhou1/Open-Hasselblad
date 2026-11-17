from pathlib import Path
import subprocess,json,sys,hashlib
H=Path(__file__).resolve().parent;P=H.parent;R=P.parents[4];E=R/'local-verification/30fps-fix-20261117i/histogram/fused-prototype-i/resident-integration';E.mkdir(parents=True,exist_ok=True);recipe=json.loads((R/'native-video/experimental/full-review-fixes-20261117/capture/build-receipt.json').read_text());helper=H/'helper-objects';helper.mkdir(exist_ok=True);pre=R/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder';stats=pre.parent/'x2v-bugfix-20261110';commands=[]
def run(c):
 c=list(map(str,c));commands.append(c);p=subprocess.run(c,capture_output=True,text=True);assert p.returncode==0,p.stdout+p.stderr;return p
objects=[]
for name in ['fused_pre.c','observed_all.c','observed_class.c','reduce.c','engine.c']:
 out=helper/(name+'.o');run([sys.executable,'-m','ziglang','cc','-target','aarch64-linux-gnu','-O2','-std=c11','-Wall','-Wextra','-Werror','-D_GNU_SOURCE','-DX2V_ANDROID','-DX2V_HIST_EXTERNAL_CONSUMER','-fPIC','-fno-stack-protector','-fno-builtin-memcmp','-ffunction-sections','-fdata-sections','-mno-outline-atomics','-I',P,'-I',pre,'-c',P/name,'-o',out]);objects.append(out)
outputs=[]
for fps in [24,25,30]:
 cc=next(c.copy()for c in recipe['commands']if '-c'in c and c[-3].endswith(f'/capture/{fps}/resident.c'));oldobj=cc[-1];cc[-3]=str(H/str(fps)/'resident.c');cc[-1]=str(H/str(fps)/'resident.o');idx=cc.index('-I');cc[idx:idx]=['-I',str(H/'runtime/anchor'),'-I',str(H),'-I',str(P),'-I',str(stats)]
 run(cc)
 pp=cc.copy();pp[pp.index('-c')]='-E';pp[-1]=str(E/f'{fps}.preprocessed.i');pp.insert(-4,'-H');p=run(pp);(E/f'{fps}.include-trace.txt').write_text(p.stderr);assert str(H/'runtime/anchor/../tools_raw_runtime.inc')in p.stderr,p.stderr
 ld=next(c.copy()for c in recipe['commands']if '-shared'in c and c[-1].endswith(f'libx2v_vot{fps}_writerfix_20261117.so'));ld=[cc[-1]if x==oldobj else x for x in ld];ld[-1]=str(H/str(fps)/f'libx2v_vot{fps}_fusedhist_candidate_20261117i.so');ld[ld.index('-o'):ld.index('-o')]=list(map(str,objects));run(ld);outputs.append(dict(fps=fps,path=ld[-1],sha256=hashlib.sha256(Path(ld[-1]).read_bytes()).hexdigest(),bytes=Path(ld[-1]).stat().st_size))
(E/'build-receipt.json').write_text(json.dumps(dict(outputs=outputs,commands=commands,baseline_reused_objects=True,only_recompiled=['resident.c','5 own fused helper objects'],external_consumer=True,extra_hist_thread=False,installed=False,camera_operations=False),indent=2)+'\n');print(json.dumps(outputs,indent=2))
