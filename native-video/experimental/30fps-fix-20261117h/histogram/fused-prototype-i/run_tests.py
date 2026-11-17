from pathlib import Path
import subprocess,json,hashlib,sys,os
H=Path(__file__).resolve().parent;R=H.parents[4];E=R/'local-verification/30fps-fix-20261117i/histogram/fused-prototype-i';E.mkdir(parents=True,exist_ok=True)
SNAP=R/'native-video/experimental/x2v-touch-tracking-20261110';pre=SNAP/'build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder';stats=pre.parent/'x2v-bugfix-20261110'
bases={24:SNAP/'bfm-ab/build/input-snapshot/native-video/experimental/x2v-bugfix-20261110/rx24trackingfused/prr_pre_classonly.c',25:SNAP/'build-g/25/input-snapshot/native-video/experimental/x2v-bugfix-20261110/rx25tools3/prr_pre_classonly.c',30:pre/'prr_pre.c'}
inputs=[R/'native-video/outputs/source-isolated-061645/raw-3920x2946-stride7936.bin',*[R/f'native-video/outputs/source-isolated-133712/sample-readback/frame-{n}-stride7936.raw'for n in [0,120,239]]]
for p in inputs:assert p.stat().st_size==3968*2946*2,(str(p),p.stat().st_size)
commands=[];reports=[]
def run(c,timeout=120):
 c=list(map(str,c));commands.append(c);p=subprocess.run(c,capture_output=True,text=True,timeout=timeout)
 if p.returncode:raise RuntimeError(' '.join(c)+'\n'+p.stdout+p.stderr)
 return p
modes=sys.argv[1:] or ['scalar','neon']
for mode in modes:
 b=E/mode;b.mkdir(exist_ok=True);flags=['clang','-O2','-std=c11','-Wall','-Wextra','-Werror','-D_GNU_SOURCE','-I',H,'-I',pre,'-I',stats]
 if mode=='scalar':flags+=['-DX2V_FORCE_SCALAR','-fno-vectorize','-fno-slp-vectorize']
 if mode=='sanitizer':flags+=['-fsanitize=address,undefined','-fno-omit-frame-pointer']
 if mode=='tsan':flags+=['-fsanitize=thread','-fno-omit-frame-pointer']
 objects=[]
 for fps,p in bases.items():
  source=p.read_text().replace('#if defined(__aarch64__)','#if defined(__aarch64__) && !defined(X2V_FORCE_SCALAR)');copy=b/f'baseline{fps}.c';copy.write_text(source)
  renames={'prr_pre_init':'init','prr_pre_free':'free','prr_pre_black':'black','prr_pre_rows':'rows','prr_pre_rows_scalar':'rows_scalar','prr_band_gain':'band_gain'}
  obj=b/f'baseline{fps}.o';run(flags+[f'-D{k}=base{fps}_{v}'for k,v in renames.items()]+['-c',copy,'-o',obj]);objects.append(obj)
 for name in ['observed_all.c','observed_class.c','fused_pre.c','reduce.c','engine.c','collector_reference.c']:
  obj=b/(name+'.o');run(flags+['-c',H/name,'-o',obj]);objects.append(obj)
 for test in (['test_engine','test_lifetime','test_boundaries'] if mode=='tsan' else ['test_parity','test_engine','test_lifetime','test_boundaries']):
  binary=b/test;run(flags+[H/(test+'.c'),*objects,'-o',binary,'-lm','-pthread']);p=run([binary,*inputs]if test=='test_parity'else[binary]);data=json.loads(p.stdout);reports.append(dict(mode=mode,test=test,result=data,exitcode=p.returncode));(b/(test+'.json')).write_text(json.dumps(data,indent=2)+'\n');print(mode,test,p.stdout.strip(),flush=True)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
report=dict(reports=reports,commands=commands,sources={p.name:sha(p)for p in H.glob('*')if p.is_file()},baseline_sources={str(p):sha(p)for p in bases.values()},real_inputs={str(p):dict(bytes=p.stat().st_size,sha256=sha(p))for p in inputs},host_machine=os.uname().machine,host_NEON_executed=True,android_Bionic_runtime_executed=False,camera_operations=False)
(E/('test-receipt-'+('-'.join(modes))+'.json')).write_text(json.dumps(report,indent=2)+'\n')
