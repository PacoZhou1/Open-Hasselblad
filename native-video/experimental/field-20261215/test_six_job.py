"""Run the shipped Android shell transaction offline. Fake only the device/volume and merger boundaries."""
from ui_stage import Path,HERE,WORK,ROOT,one
import json,os,tarfile,subprocess,tempfile,re,hashlib
mk=ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
def scripts(version):
    folder=WORK.parent/version/'release'
    desc=json.loads((folder/'manifest.json').read_text())
    raw=folder/desc['package']
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==desc['sha256']
    with tarfile.open(raw) as t:
        names=['six-job.sh','six-session.sh','supervisor.sh']
        return [t.extractfile('payload'+str(Path(desc['supervisor']).parent/name)).read().decode()for name in names]
model=r'''
sync(){ :; }
getprop(){ echo running; }
get(){ echo stable; }
read1(){ cat "$dev/$1"; }
put(){ echo "$3" > "$dev/$1"; }
idle(){ return 0; }
healthy(){ return 0; }
store_ready(){ [ "$tag" != storage ]; }
listing(){ find "$dev/DCIM" -name '*.3FR' | sed "s|^$dev|/mnt/media_rw/ssd|" | LC_ALL=C sort >"$1"; }
timeout(){
    echo 1 >>"$dev/clicks"
    for i in 71 72 73 74 75 76;do
        number=$i
        [ "$i:$tag" != 76:unrelated ] || number=79
        [ "$i:$tag" != 76:short ] || continue
        echo sample > "$dev/DCIM/100HASBL/B00046$number.3FR"
    done
    [ "$tag" != timeout ]
}
'''
wrapper=r'''
sync(){ :; }
stat(){ [ -s "$3" ] && echo 815014936; }
timeout(){
    case "$*" in
        *-p*) printf '%s\n' 'drive_mode = E_DriveModes_Single(0)' 'stream_group = E_StreamGroup_Still16bit(0)' 'live_view_state = E_LiveViewState_Active(1)';;
        *--merge-rggb*)
            [ "$#" = 10 ] && [ "$3" = --merge-rggb ] || return 90
            printf '%s\n' "$@" > "$dev/merge_args"
            if [ "$tag" = motion ];then echo 'ambiguous, moving or off-grid';return 1;fi
            if [ "$tag" = full ];then echo 'no space';return 1;fi
            echo data > "$4"
            echo 'PASS 23310x17482 GRBG';;
        *)return 88;;
    esac
}
'''
def prepare(dev,job,capture):
    def rewrite(raw):
        return raw.replace('/tmp/x2v-product',str(dev)).replace('/tmp/x2v-live',str(dev)).replace('/proc/uptime',str(dev/'time'))
    # Keep the ownership and photo guards, including exact JSON delimiters.
    job=re.sub(r'^dir=/blackbox/[^\n]+','dir="$dev"',job,flags=re.M)
    job=re.sub(r'^merge=/system/bin/[^\n]+','merge=/usr/bin/true',job,flags=re.M)
    job=job.replace('SSD=/mnt/media_rw/ssd','SSD="$dev"')
    job=one(job,'set -- $(cat "$p/photos")','set -- $(sed "s|^/mnt/media_rw/ssd|$dev|" "$p/photos")')
    job=job.replace('/proc/mounts',str(dev/'mounts')).replace('sh "$dir/six-session.sh"', '"$mk" "$dir/six-session.sh"')
    job=one(job,'report setup',wrapper+'\nreport setup')
    capture=capture.replace('/blackbox/x2v-*/six-*',str(dev)+'/six-*')
    capture=capture[:capture.index('listing(){')]+capture[capture.index('log begin'):]
    capture=one(capture,'journal(){',model+'\njournal(){')
    (dev/'six-job.sh').write_text(rewrite(job))
    (dev/'six-session.sh').write_text(rewrite(capture))
    (dev/'time').write_text('35.90 17.10\n')
    (dev/'mounts').write_text('disk /mnt/media_rw/ssd exfat rw,nosuid\n')
    (dev/'DCIM/100HASBL').mkdir(parents=True)
    (dev/'DCIM/100HASBL/B0004670.3FR').write_bytes(b'old')
def scenario(job,capture,sup,name,expect):
    with tempfile.TemporaryDirectory() as tmp:
        dev=Path(tmp)
        prepare(dev,job,capture)
        old={'image_format':'E_ImageFormat_RawHeif(3)','ael_user':'false','ael_reset_after_exposure':'true',
             'drive_mode':'E_DriveModes_Single(0)','multishot_control_mode':'E_MultiShotMode_SingleShot(0)',
             'live_view_state':'E_LiveViewState_Active(1)','stream_group':'E_StreamGroup_Still16bit(0)',
             'ae_lock_enabled':'true','exposures_in_multishot_session':'5' if name=='short' else '6'}
        def put(k,v):(dev/k).write_text(v+'\n')
        for k,value in old.items():put(k,value)
        token='1734938300000-3'
        state=dict(six_ticket=token,job_kind='six',photo_ready=False,mode='photo',session='down',
                   source_pid=0,usb_hold=name=='host',phase='idle',fresh=True)
        if name=='video':state.update(mode='video',session='up',source_pid=35)
        if name=='stale':state.update(six_ticket='other')
        put('state.json',json.dumps(state,separators=(',',':')))
        if name=='lost':
            put('six-active','previous')
            (dev/'six-previous').mkdir()
            for k in ['ael_user','ael_reset_after_exposure','image_format']:
                put('six-previous/'+('format' if k=='image_format' else k),old[k])
            put('six-previous/stage','requested')
            put('image_format','E_ImageFormat_Raw(0)')
            put('ael_user','true')
            put('multishot_control_mode','E_MultiShotMode_Auto6(2)')
        target=dev/'X2V_400MP/X2V_400MP_B0004671.dng'
        if name=='exists':
            target.parent.mkdir()
            target.write_bytes(b'original')
        p=subprocess.run([mk,dev/'six-job.sh',token,'recover' if name=='lost' else 'capture'],
            timeout=14,env={**os.environ,'dev':tmp,'tag':name,'mk':str(mk)},cwd=dev,text=True,capture_output=True)
        def get(f):return (dev/f).read_text().strip()if (dev/f).exists()else ''
        assert p.returncode==expect,(name,p.returncode,p.stdout,p.stderr,get('six-'+token+'/events'),get('six-'+token+'/merge.log'))
        assert all(get(k)==v for k,v in old.items())
        assert not (dev/'six-active').exists()
        assert (dev/'DCIM/100HASBL/B0004670.3FR').read_bytes()==b'old'
        assert get('clicks')==('' if name in ['lost','video','host','storage','stale'] else '1')
        if name=='exists':assert target.read_bytes()==b'original'
        elif name=='ok':
            assert target.read_text().strip()=='data'
            assert [Path(p).name for p in get('merge_args').splitlines()[-6:]]==[f'B00046{i}.3FR' for i in range(71,77)]
        else:assert not target.exists()
        print(name,expect,flush=True)
def run(v):
    code=scripts(v)
    assert '''"six_ticket":"'$SIX_TICKET'","job_kind":"'$JOB_KIND'"''' in code[-1]
    cases=dict(ok=0,lost=33,motion=31,short=26,unrelated=28,exists=32,full=32,timeout=26,video=10,host=10,storage=10,stale=30)
    for name,expected in cases.items():scenario(*code,name,expected)
    (WORK/(v+'-job-cases.json')).write_text(json.dumps(dict(offlineMock=True,tests=cases),indent=2)+'\n')
if __name__=='__main__':
    import sys
    run(sys.argv[1] if len(sys.argv)>1 else '20261215z8')
