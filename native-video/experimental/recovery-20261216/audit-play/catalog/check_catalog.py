"""A9/B1 package catalog only. All files, drivers and mount tables are local fixtures."""
import hashlib,json,os,shutil,statistics,subprocess,tarfile,tempfile,time
from pathlib import Path
import mixed_catalog as patch
SHELL=shutil.which('mksh') or '/bin/sh'
OUT=Path(__file__).resolve().parents[5]/'local-verification/recovery-20261216/audit-play/catalog'
LOCAL=OUT.parents[2]
OUT.mkdir(exist_ok=True,parents=True)
STOCK='/mnt/media_rw/ssd/X2V_RAW'
def sha(b):return hashlib.sha256(b).hexdigest()
def read_pkg(ver):
    rel=LOCAL/'recovery-20261216'/ver/'release'
    manifest=json.loads((rel/'manifest.json').read_text())
    with tarfile.open(rel/manifest['package']) as t:
        def text(name):
            k='/blackbox/x2v-shutter-'+ver+'/'+name
            b=t.extractfile('payload'+k).read()
            assert sha(b)==manifest['files'][k]
            return b.decode()
        return text('supervisor.sh'),text('flat.awk')

HEADER=r'''
set -u
LC_ALL=C; export LC_ALL
CLIPS=media REC=cache RUN=run
S_ST=ready JOB= USB_LEND_HOLD=0 BOOT_PENDING=0 BOOT_FAILURE=0 GUI_OK=1
now() { NOW=99; }
cs() { CS=99; }
log() { printf '%s\n' "$*" >> "$RUN/events"; }
# The isolated model controls the moment between scan completion and reap.
bg() { ( "$@" ); queued_rc=$?; BG_PID=90 BG_PS=1; }
reap_bg() { BG_RC=""; if [ "$#" -gt 0 ];then BG_RC=$queued_rc;fi; }
'''
def prepare(folder,version,fast):
    s,index=read_pkg(version)
    if fast:
        baseline=s
        s=patch.supervisor(s);index=patch.index(index)
        assert s[:s.index('CAT_JOB=""')]==baseline[:baseline.index('CAT_JOB=""')]
        for text in [s,baseline]:
            assert text.count('catalog_add() {')==1
        def saving(t):return t[t.index('catalog_entry() {'):t.index('INDEX_AWK=')]
        assert saving(s)==saving(baseline)
        subprocess.run([SHELL,'-n'],input=s,text=True,check=True)
    # Never execute a supervisor. Isolate only the catalog functions, substituting
    # both mount tables, log sink, media and state roots under our temporary home.
    cat=s[s.index('CAT_JOB=""'):s.index('# Only the cold-start preference')]
    cat=cat.replace('</proc/mounts','< "$RUN/mounts"').replace('</proc/self/mountinfo','< "$RUN/mountinfo"')
    cat=cat.replace('INDEX_AWK=/blackbox/x2v-shutter-'+version+'/flat.awk','INDEX_AWK=./index.awk')
    assert '/proc/' not in cat and '/blackbox/' not in cat
    assert 'odindb-' not in cat and 'setprop' not in cat and 'adb ' not in cat
    (folder/'index.awk').write_text(index)
    (folder/'catalog.sh').write_text(HEADER+cat)

def model(folder,request='catalog; catalog_step',prefix='',expect=0):
    script=prefix+'\n. ./catalog.sh\n'+request+'\n'+"printf '%s %s %s' \"${BG_RC:-none}\" \"$CAT_EMPTY_TRIES\" \"$SAVE_WAIT\"\n"
    start=time.monotonic()
    p=subprocess.run([SHELL,'-c',script],cwd=folder,text=True,capture_output=True,timeout=25)
    ms=(time.monotonic()-start)*1e3
    assert p.returncode==0 and not p.stderr,(p.returncode,p.stdout,p.stderr[:500])
    rc=p.stdout.split()[0]
    assert str(expect)==rc,(p.stdout,(folder/'run/events').read_text()[-230:])
    return round(ms,3)

def populate(folder,kind):
    for name in ('media','cache','run'):(folder/name).mkdir()
    (folder/'run/events').touch()
    mount(folder,71)
    files={'flat':'remaining-20261214/transition/catalog/final.json',
           'older':'prr-flat-storage-20261017/live-catalog.json'}
    cases=list(files) if kind=='mixed' else [kind]
    expected=[]
    for group in cases:
        x=json.loads((LOCAL/files[group]).read_text(),parse_float=str)
        for t in x['clips']:
            clip=dict(t)
            for item in ('source','thumbnail'):
                if clip[item]:
                    assert clip[item].startswith(STOCK+'/') and '..' not in clip[item]
                    clip[item]='media'+clip[item][len(STOCK):]
                    path=folder/clip[item]
                    path.parent.mkdir(exist_ok=True,parents=True)
                    path.touch()
            media=Path(clip['source'])
            if media.parent==Path('media'):
                meta=folder/'media/.x2v-meta'/(clip['id']+'.json')
                meta.parent.mkdir(exist_ok=True)
                data='{"schema":1,"format":"ProRes RAW","width":3888,"height":2912,'
            else:
                meta=folder/media.parent/'clip.json'
                data='{'
            meta.write_text(data+'"duration":'+str(clip['duration'])+',"bytes":'+str(clip['bytes'])+',"error":0}\n')
            clip['duration']=float(clip['duration'])
            expected.append(clip)
    return sorted(expected,key=lambda t:(t['id'].split('_',2)[2],t['id']),reverse=True)

def mount(d,num):
    (d/'run/mounts').write_text('fake /mnt/media_rw/ssd rw\n' if num else '')
    (d/'run/mountinfo').write_text(f'{num} 1 1:2 / /mnt/media_rw/ssd rw\n' if num else '')
def load(d):return json.loads((d/'cache/catalog.json').read_text())['clips']

def benchmark(kind):
    rows=[]
    pristine=None
    for fast in (False,True,True,False):
        with tempfile.TemporaryDirectory(dir=OUT) as td:
            d=Path(td)
            expected=populate(d,kind)
            prepare(d,'20261216b1',fast)
            cold=model(d)
            raw=(d/'cache/catalog.json').read_bytes()
            assert load(d)==expected
            if pristine is None:pristine=raw
            assert pristine==raw
            warm=model(d)
            assert load(d)==expected and (d/'cache/catalog.json').read_bytes()==pristine
            logs=(d/'run/events').read_text()
            assert ('catalog_mixed ok' in logs)==fast
            assert ('catalog_flat ok' in logs)==(not fast and kind=='flat')
            row=dict(candidate=fast,first_ms=cold,repeat_ms=warm)
            rows.append(row)
            print(kind,row,flush=True)
    return dict(count=len(expected),hash=sha(pristine),runs=rows)

def edges(ver):
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        d=Path(td)
        for s in ('media','cache','run'):(d/s).mkdir()
        mount(d,101)
        prepare(d,ver,True)
        media=d/'media'
        rec=d/'cache/catalog.json'
        names=['X2V_'+x+'_20261215_121212'for x in ['DNG','H264','PRR']]
        raw='{"duration":3.250,"error":0,"bytes":9162347678}\n'
        for i,n in enumerate(names):
            a=media/n;a.mkdir()
            (a/['proxy.mp4','clip.mp4','clip.mov'][i]).touch()
            (a/'clip.json').write_text(raw)
        (media/names[0]/'thumb.ppm').touch()
        model(d)
        assert [x['id'] for x in load(d)]==names[::-1]
        assert load(d)[-1]['thumbnail'].endswith('/thumb.ppm')
        meta=media/'.x2v-meta';meta.mkdir()
        duplicate=names[-1]
        (media/(duplicate+'.mov')).touch()
        (meta/(duplicate+'.json')).write_text(raw.replace('3.250','2.001'))
        for token in ('lost.txt','X2V_PRR_20261215_230000.mov','X2V_PRR_20261215_130000.mov.partial','X2V_PRR_..invalid.mov'):
            (media/token).touch()
        (media/'X2V_PRR_20241231_122121').mkdir()
        (media/'X2V_H264_20261019_160639').symlink_to('X2V_H264_20261215_121212')
        (media/'X2V_PRR_20261215_235959.mov').symlink_to(duplicate+'.mov')
        (meta/'X2V_PRR_20261215_235959.json').write_text(raw)
        model(d)
        assert len(load(d))==3 and load(d)[0]['source'].endswith(duplicate+'.mov')
        assert load(d)[0]['duration']==2.001 and load(d)[0]['bytes']==9162347678
        before=rec.read_bytes()
        for corrupt in ('','{truncated',raw*2,raw.replace('3.250','"dummy"'),raw.replace('3.250','1,"duration":2')):
            (meta/(duplicate+'.json')).write_text(corrupt)
            model(d,expect=75)
            assert before==rec.read_bytes()
        (meta/(duplicate+'.json')).write_text(raw.replace('"error":0','"error":6'))
        model(d)
        assert len(load(d))==3 and load(d)[0]['source'].endswith('/clip.mov')
        # A valid header with nonzero error or a zero duration never becomes playable.
        (media/names[0]/'clip.json').write_text(raw.replace('3.250','0.0'))
        (media/names[1]/'clip.json').write_text(raw.replace('"error":0','"error":2'))
        model(d)
        assert len(load(d))==1
        before=rec.read_bytes()
        for guard in ('timeout() { return 124; }','mv() { return 1; }',
                      'timeout() { if [ "$2" = awk ]; then return 1;fi; shift;command "$@"; }'):
            model(d,prefix=guard,expect=75)
            assert rec.read_bytes()==before
        (media/names[0]/'clip.json').write_text(raw)
        mount(d,0)
        model(d,expect='none')
        assert rec.read_bytes()==before
        mount(d,101)
        model(d,request='catalog; printf "102 1 1:2 / /mnt/media_rw/ssd rw\\n" > run/mountinfo; catalog_step',expect=75)
        assert rec.read_bytes()==before
        model(d,request='catalog; S_ST=recording; catalog_step',expect=75)
        assert rec.read_bytes()==before
        # Old scan completed; a new save races *before* reaping it. Use the
        # untouched catalog_add and deliberately delay the requested rescan.
        new='X2V_PRR_20261216_010203'
        (d/'run/new.json').write_text(raw)
        model(d,request=f'''catalog
            : > media/{new}.mov
            cp run/new.json media/.x2v-meta/{new}.json
            catalog_add {new}
            catalog_step
            cp cache/catalog.json run/after-race
            catalog_step
            catalog_add {new}''')
        after=json.loads((d/'run/after-race').read_bytes())['clips']
        assert after[0]['id']==new and len(after)==2
        assert load(d)[0]['id']==new and len(load(d))==3
        assert (d/'run/events').read_text().count('catalog_mixed stale')==1
        before=rec.read_bytes()
        media.rename(d/'stored');media.mkdir()
        model(d,expect=76);assert rec.read_bytes()==before
        model(d,request='catalog; catalog_step; printf "103 1 1:2 / /mnt/media_rw/ssd rw\\n" > run/mountinfo; catalog; catalog_step',expect=76)
        assert rec.read_bytes()==before
        model(d,request='catalog; catalog_step; catalog; catalog_step')
        assert load(d)==[]
        model(d);assert load(d)==[]
        print(ver,'PASS mixed, old-only, duplicate, missing, symlinks, error metadata, read/rename failure, mount, save race, confirmed empty',flush=True)

def sidecars(ver):
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        d=Path(td)
        for name in ('media/.x2v-meta','cache','run'):(d/name).mkdir(parents=True)
        mount(d,51)
        expected={}
        root=LOCAL/'recovery-20261216/device'
        cases=sorted((LOCAL/'quality-20261212').glob('X2V_PRR_*.json'))
        cases+=sorted((root/'20261216a6').glob('*/X2V_PRR_*.json'))
        for file in cases:
            if '.motion.' in file.name:continue
            j=json.loads(file.read_text())
            if j.get('format')!='ProRes RAW':continue
            (d/'media/.x2v-meta'/file.name).write_bytes(file.read_bytes())
            (d/'media'/(file.stem+'.mov')).touch()
            expected[file.stem]=(j['duration'],j['bytes'])
        for fmt,codec in [('h264','H264'),('prores_raw','PRR')]:
            old=LOCAL/'preview-debug-20261015/crop-media-trial'/fmt/'clip.json'
            j=json.loads(old.read_text());id='X2V_'+codec+'_20261015_111222'
            folder=d/'media'/id
            folder.mkdir();(folder/'clip.json').write_bytes(old.read_bytes())
            (folder/('clip.mp4' if codec=='H264'else 'clip.mov')).touch()
            expected[id]=(j['duration'],j['bytes'])
        assert len(expected)==9
        reference=None
        for enabled in (False,True):
            prepare(d,ver,enabled); model(d)
            assert {v['id']:(v['duration'],v['bytes']) for v in load(d)}==expected
            b=(d/'cache/catalog.json').read_bytes()
            assert reference in (None,b)
            reference=b
        print(ver,'PASS sidecars',len(expected),sha(b)[:12],flush=True)

if __name__=='__main__':
    for ver in ('20261216a9','20261216b1'):sidecars(ver)
    for ver in ('20261216a9','20261216b1'):edges(ver)
    doc={k:benchmark(k) for k in ('flat','mixed','older')}
    doc['evidence']=dict(shell=Path(SHELL).name,real_sidecars_per_version=9,
        versions=['20261216a9','20261216b1'],conditions='Temporary model; no device timing.',
        source={k:sha((patch.HERE/k).read_bytes())for k in ('mixed.inc','mixed_catalog.py','mixed.awk')})
    (OUT/'timings.json').write_text(json.dumps(doc,indent=2)+'\n')
