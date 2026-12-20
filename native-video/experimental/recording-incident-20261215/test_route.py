"""Exercise the exact shipped watcher under missing, mixed and negative replies."""
from logic import *
from tempfile import TemporaryDirectory
import subprocess
def test():
    s=parts()
    _,q=source()
    m=(N.parent/'af-drive-20261214/test_watch.sh').read_text()
    h=m[:m.index("normal='SlowBurst")]
    h=one(h,'[ "$n" -lt 4 ]','[ "$n" -lt 15 ]')
    h=one(h,'case "$6:$#" in',r'''case "$2" in
    */x2v_s9state_*) case "$TEST" in
        no_reply|recovery|timeout|alternate) exit 142;;
        focused) echo '0 6 3';;
        dropped) echo '0 6 0';;
        wrong_drive) echo '0 0 3';;
        policy) echo '2097152 6 3';;
        malformed) echo '0 6 3 9';;
        *,*) exit 33;;
        *) echo '0 6 3';;
    esac;exit 0;;
esac
case "$6:$#" in''')
    h=one(h,' *drive_mode*)',r''' *drive_mode*)
    n=$(cat "$d/n")
    case "$TEST" in
        no_reply|focused|dropped|wrong_drive|policy|malformed) exit 142;;
        recovery) if [ "$n" -ge 1 ] && [ "$n" -le 5 ];then exit 142;fi;;
        alternate) if [ $((n%2)) = 1 ];then exit 142;fi;;
        partial) echo "drive_mode = E_DriveModes_SlowBurst(6)";exit 0;;
        transient) if [ "$n" = 1 ];then echo "drive_mode = E_DriveModes_SlowBurst(6)";echo "forward_input_events = E_CameraKeyOption_None(0)";exit 0;fi;;
    esac''')
    h+=r'''
export TEST
case "$2" in
    Q) TEST=focused;run viewfinder 'Afc(4)' 14 'SlowBurst(6)' 'Override(3)'
       [ "$(cat "$d/drive-lost")" = "$owner" ] || exit 31;echo 'Q reproduced';exit 0;;
esac
for TEST in recovery focused alternate partial transient;do
    run viewfinder 'Afc(4)' 14 'SlowBurst(6)' 'Override(3)'
    [ ! -e "$d/drive-lost" ] || { cat "$d/log";exit 27; }
    if [ "$TEST" = focused ] || [ "$TEST" = partial ];then
        if grep -q ' -m find_focus' "$d/actions";then exit 32;fi
    fi
done
for TEST in no_reply dropped wrong_drive policy malformed;do
    run viewfinder 'Afc(4)' 14 'SlowBurst(6)' 'Override(3)'
    [ "$(cat "$d/drive-lost")" = "$owner" ] || { cat "$d/log";exit 34; }
    if [ "$TEST" = no_reply ];then
        grep -q 'observability_timeout' "$d/log" || exit 36
        [ "$(cat "$d/n")" -ge 10 ] || exit 37
    fi
done
echo 'PASS: 5 temporary losses vs 5 confirmed/extended failures'
'''
    with TemporaryDirectory() as td:
        t=Path(td)
        script=t/'test.sh';script.write_text(h)
        watch=t/'af-watch.sh'
        for version,data in [('Q',q['/blackbox/x2v-shutter-20261215q/af-watch.sh']),('R',s['af-watch.sh'].encode())]:
            watch.write_bytes(data)
            subprocess.run(['sh',script,watch,version],check=True,timeout=15)
        subprocess.run(['sh',N.parent/'af-drive-20261214/test_watch.sh',watch],check=True)
        sys.path.insert(0,str(N.parent/'record-response-20261214/latency'))
        from verify_job import simulate
        simulate(parallel=True,candidate=s['supervisor.sh'])
if __name__=='__main__':test()
