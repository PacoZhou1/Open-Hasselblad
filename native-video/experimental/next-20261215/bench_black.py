from measure_rows import *
def run():
    out={}
    with tempfile.TemporaryDirectory()as td:
        root=Path(td)
        for n in (1,2):
            prog=root/'bench'
            cmd=['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','-I',HERE,'-I',SRC,
                 '-I',src,'-I',FUS,'-DOB_BANKS='+str(n),HERE/'check_black.c','-o',prog]
            subprocess.run(cmd+['-fsanitize=address,undefined','-fno-sanitize-recover=all'],check=True)
            subprocess.run([prog],check=True,timeout=20)
            subprocess.run(cmd,check=True)
            out[n]=summarize(subprocess.check_output([prog,'time'],text=True,timeout=15))
            print(n,out[n],flush=True)
        out['camera_raw']=[]
        for p in sorted((ROOT/'native-video/outputs').glob('source-isolated-*/*/frame-*-stride7936.raw')):
            r=subprocess.run([prog,'time',p],text=True,capture_output=True,timeout=12,check=True)
            row=dict(digest=sha(p),black_with_test_bias=float(r.stderr),**summarize(r.stdout))
            print(p.name,row['image']['paired_ratio_q25_q50_q75'],flush=True)
            out['camera_raw'].append(row)
        assert out['camera_raw']
    out['sha256']=sha(HERE/'ob_packed.h')
    out['tests_per_variant']=140
    OUT.mkdir(exist_ok=True,parents=True)
    (OUT/'black.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
