from test_continuity import *
import subprocess,hashlib
def test():
    d=OUT/'g50/clock'
    receipt=json.loads((d/'receipt.json').read_text())
    for key,p in [('callback',d/'frame_evidence.h'),('tail',HERE/'long_ids.h'),('binary',d/'g50.so')]:
        assert receipt[key]==hashlib.sha256(p.read_bytes()).hexdigest()
    r={'simulated':True,'receiver':receipt['binary'],'negative':{}}
    with TemporaryDirectory()as td:
        dest=Path(td)
        subprocess.run(['clang','-std=c11','-D_DARWIN_C_SOURCE','-O2','-Wall','-Wextra','-Werror',
            '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',d,'-I',HERE,
            HERE/'check_long.c','-o',dest/'check'],check=True)
        subprocess.run([dest/'check'],cwd=td,check=True,timeout=8)
        movie_data,(size,n,rate,total)=build_table()
        assert (dest/'limit').stat().st_size==64+(92160-4096)*12
        span=(n-1)*20000
        m=dict(fps=rate,width=3888,height=2912,fourcc='aprn',frames=n,bytes=total,
            seen=n,dropped=0,lost=0,error=0,source_span_raw=span)
        saved=dict(m,codec='prores_raw',state='idle',last_clip='/test/.x2v-staging/demo',
            copied=n,submitted=n,harvested=n,written=n,copy_errors=0)
        quality=f"""X2V_QUALITY clock samples={n} first=500 last={499+n} breaks=0 reversals=0 span={span} longest=20000
X2V_QUALITY v14 hf=still2 seen={n} active={n} bypass=0 missing=0 video_iso=6400:6400"""
        for name,value in [('meta.json',json.dumps(m)),('saved',json.dumps(saved)),('size',str(size)),
                           ('clip','/test/demo.mov'),('quality',quality)]:
            (dest/name).write_text(value)
        (dest/'tail').write_bytes(movie_data)
        proof=dest/'g50-ids.bin'
        original=proof.read_bytes()
        p=audit(dest)
        assert p['native_covered']==n and p['all_ids'] and not p['full_detail']
        r.update(seconds=p['seconds'],id_count=n,detailed=p['prefix'],tail_bytes=len(original))
        for name,offset,why in [('pid',8,'stale clock'),('clip',16,'stale clock'),
                ('last source ID',-4,'source'),('late clock',64+(n-4096-3)*8+2,'source cadence'),
                ('missing sample',-12,'gaps'),('start timestamp',24,'stale clock')]:
            data=bytearray(original)
            if name=='missing sample':
                data[-12:-8]=struct.pack('<I',500+n-2)
            else:data[offset]^=1
            proof.write_bytes(data)
            r['negative'][name]=rejects(lambda:audit(dest),why)
        proof.write_bytes(original[:-1])
        r['negative']['short receipt']=rejects(lambda:audit(dest),'wrong clock length')
        proof.unlink()
        limited=audit(dest)
        assert limited['native_covered']==4096 and not limited['all_ids']
    (d/'test.json').write_text(json.dumps(r,indent=2)+'\n')
    print(r)
if __name__=='__main__':test()
