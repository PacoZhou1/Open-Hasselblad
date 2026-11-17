from pathlib import Path
import hashlib,shutil,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
BASE=ROOT/'releases/x2v-20261116c/files'
CASE='/blackbox/x2v-motion-20261117'
oldgui='gui-tracking-20261116b';newgui='gui-tracking-20261117m'
gui=HERE/newgui
shutil.copytree(BASE/'blackbox/x2v-native-20261011'/oldgui,gui,dirs_exist_ok=True)
def edit(path,changes):
    text=path.read_text(encoding='utf-8')
    for a,b in changes:
        assert text.count(a)==1,(path.name,a,text.count(a));text=text.replace(a,b,1)
    path.write_text(text,encoding='utf-8')
settings=gui/'ExperimentalVideoSettings.qml'
s=settings.read_text(encoding='utf-8').replace('index === 6','index === 7').replace('index !== 6','index !== 7')
settings.write_text(s,encoding='utf-8')
edit(settings,[
 ('    property bool histogramEnabled: false','    property bool histogramEnabled: false\n    property bool videoIbisEnabled: false\n    signal videoIbisRequested(bool enabled)\n    function toggleVideoIbis() { if (!editable) return false; videoIbisRequested(!videoIbisEnabled); return true; }'),
 ('"直方图", "录像状态"','"直方图", "视频防抖", "录像状态"'),
 ('visible: index !== 2 && index !== 5','visible: index !== 2 && index !== 5 && index !== 6'),
 ('visible: index === 2 || index === 5','visible: index === 2 || index === 5 || index === 6'),
 ('value: index === 5 ? root.histogramEnabled :','value: index === 6 ? root.videoIbisEnabled : index === 5 ? root.histogramEnabled :'),
 ('else if (index === 5) root.toggleHistogram();','else if (index === 5) root.toggleHistogram();\n                        else if (index === 6) root.toggleVideoIbis();')])
edit(gui/'ExperimentalVideoUi.qml',[
 ('    property bool histogramEnabled:false','    property bool histogramEnabled:false\n    property bool videoIbisEnabled:false\n    signal videoIbisRequested(bool enabled)\n    function toggleVideoIbis(){return settings.toggleVideoIbis();}'),
 ('ExperimentalVideoSettings { id:settings;','ExperimentalVideoSettings { id:settings;videoIbisEnabled:root.videoIbisEnabled;onVideoIbisRequested:(enabled)=>root.videoIbisRequested(enabled);')])
main=gui/'main.qml'
edit(main,[
 ('                histogramEnabled: root.rawHistogramEnabled\n                onHistogramRequested:', '                videoIbisEnabled: root.videoIbisEnabled\n                onVideoIbisRequested: (enabled) => root.setVideoIbisPreference(enabled)\n                histogramEnabled: root.rawHistogramEnabled\n                onHistogramRequested:'),
 ('    property bool rawHistogramEnabled: false','''    property bool videoIbisEnabled: false
    function readVideoIbisPreference() {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", "file:///blackbox/x2v-native-20261011/product/video-ibis.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.videoIbisEnabled = String(xhr.responseText || "").trim() === "1"; };
        xhr.send();
    }
    function setVideoIbisPreference(enabled) {
        var xhr = new XMLHttpRequest();
        xhr.open("PUT", "file:///blackbox/x2v-native-20261011/product/video-ibis.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.readVideoIbisPreference(); };
        xhr.send(enabled ? "1\\n" : "0\\n");
    }
    property bool rawHistogramEnabled: false'''),
 ('Component.onCompleted: { root.readHistogramPreference();','Component.onCompleted: { root.readVideoIbisPreference(); root.readHistogramPreference();'),
 ('else if (/^histogramtoggle\\d*$/.test(cmd))','else if (/^ibistoggle\\d*$/.test(cmd)) { if (experimentalUiLoader.item) experimentalUiLoader.item.toggleVideoIbis(); }\n                else if (/^histogramtoggle\\d*$/.test(cmd))')])
loader=(BASE/'system/lib64/libx2v_gui_meter_20261116b.so').read_bytes();assert len(oldgui)==len(newgui)
n=loader.count(oldgui.encode('utf-16-le'));assert n>0
loader=loader.replace(oldgui.encode('utf-16-le'),newgui.encode('utf-16-le'));(HERE/'libx2v_gui_motion_20261117a.so').write_bytes(loader)
flat=(ROOT/'releases/x2v-20261017-flat-prr/files/system/etc/x2v/x2v_flat_storage_20261017a.sh').read_text(encoding='utf-8')
marker='    mv -n "$xs_dir/clip.mov" "$xs_mov" || return 6';assert flat.count(marker)==1
flat=flat.replace(marker,'''    for xs_ext in imu frames json dqbuf ibis packets displacement; do
        if [ -f "$xs_dir/motion.$xs_ext" ]; then
            mv -n "$xs_dir/motion.$xs_ext" "$CLIPS/.x2v-meta/$xs_id.motion.$xs_ext" || return 6
            [ ! -e "$xs_dir/motion.$xs_ext" ] || return 4
        fi
    done
    if [ -f "$xs_dir/motion.gcsv" ]; then
        mv -n "$xs_dir/motion.gcsv" "$CLIPS/$xs_id.gcsv" || return 6
        [ ! -e "$xs_dir/motion.gcsv" ] || return 4
    fi
    # Persist the new sidecar directory entries before making the MOV visible.
    # File contents were already fsynced by the capture worker.
    "$X2V_FILE_SYNC" "$CLIPS/.x2v-meta" "$xs_dir" || return 6
'''+marker,1)
(HERE/'flat-motion.sh').write_text(flat,encoding='utf-8')
session=(BASE/'system/etc/x2v/x2v_video_session_20261116c.sh').read_text(encoding='utf-8')
for fps in (24,25,30):
    old=f'/system/lib64/libx2v_vot{fps}_meta_20261116c.so';new=f'/system/lib64/libx2v_vot{fps}_motion_20261117a.so'
    before=hashlib.sha256((BASE/old.lstrip('/')).read_bytes()).hexdigest();after=hashlib.sha256((HERE/str(fps)/Path(new).name).read_bytes()).hexdigest()
    assert session.count(old)==1 and session.count(before)==1
    session=session.replace(old,new).replace(before,after)
needle='PRELOAD=$OBSERVER:$LIB:$GUARD';assert session.count(needle)==1
session=session.replace(needle,needle+':/system/lib64/libx2v_motion_capture_20261117a.so\nexport X2V_MOTION_CAPTURE=NATIVE_MOTION_20261117\nexport X2V_MOTION_TRACE_DQ=1')
needle='. /system/etc/x2v/x2v_flat_storage_20261017a.sh';assert session.count(needle)==1
session=session.replace(needle,'. '+CASE+'/flat-motion.sh')
(HERE/'session-capture.sh').write_text(session,encoding='utf-8')
supervisor=(BASE/'system/etc/x2v/x2v_video_supervisor_20261116c.sh').read_text(encoding='utf-8')
for a,b in [('SESSION=$ETC/x2v_video_session_20261116c.sh','SESSION='+CASE+'/session-capture.sh'),('/system/lib64/libx2v_gui_meter_20261116b.so','/system/lib64/libx2v_gui_motion_20261117a.so'),(hashlib.sha256((BASE/'system/lib64/libx2v_gui_meter_20261116b.so').read_bytes()).hexdigest(),hashlib.sha256(loader).hexdigest()),(oldgui,newgui)]:
    assert a in supervisor,a;supervisor=supervisor.replace(a,b)
(HERE/'supervisor-capture.sh').write_text(supervisor,encoding='utf-8')
for p in ('session-capture.sh','supervisor-capture.sh','flat-motion.sh'):subprocess.run(['sh','-n',str(HERE/p)],check=True)
(HERE/'runtime-ready.json').write_text(json.dumps({'gui':str(gui),'loader_string_replacements':n,'mode':'temporary candidate; permanent boot remains 20261116c','motion_sensor_rate':'native 200Hz requested; on-camera observed approximately 199.2Hz at 24/25/30fps'},indent=2)+'\n')
print('Prepared GUI, native recording/IMU runtime and sidecar publication')
