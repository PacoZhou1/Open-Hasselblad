"""Offline adapter; never advertise seeking against older playback services."""
from make_player import one,OUT,ROOT,HERE,subprocess,sys,shutil
UI=ROOT/'local-verification/remaining-20261214/20261214j/ui'
def surface(s):
    s=one(s,'    function pollState() {',"""    function pollState() {
        if (root.posting || root.closing) return;
        var epoch = operationEpoch;""")
    s=one(s,'if (root.closing || token !== activeSession',
        'if (epoch !== root.operationEpoch || root.posting || root.closing || token !== activeSession')
    s=one(s,'            canResume: phase === "paused"',"""            canResume: phase === "paused",
            canSeek: st.seekable === true && ["paused","playing","ended"].indexOf(phase)>=0""")
    s=one(s,'        publish(phase, extra);',"""        if (phase !== "loading") deadline.stop();
        publish(phase, extra);""")
    start=s.index('    function handle(command)')
    return s[:start]+(HERE/'guard.inc').read_text()+s[s.index('    Timer {',start):]

def controls(s):
    s=one(s,'    signal seekRequested(real seconds)','''    signal seekRequested(real seconds)
    property bool scrubbing:false
    property real seekTarget:0
    readonly property real shownPosition:scrubbing ? seekTarget : player.position
    onSeekEnabledChanged: if (!seekEnabled) scrubbing=false''')
    s=one(s,'Catalog.time(player.position)','Catalog.time(root.shownPosition)')
    s=one(s,'player.position / player.duration','root.shownPosition / player.duration')
    return one(s,'                onClicked: mouse => root.seekRequested(Math.max(0, Math.min(1, mouse.x / width)) * player.duration)',
'''                preventStealing:true
                function at(x) {return Math.max(0, Math.min(1, x/width))*player.duration;}
                onPressed: mouse => {root.seekTarget=at(mouse.x); root.scrubbing=true;}
                onPositionChanged: mouse => {if(root.scrubbing)root.seekTarget=at(mouse.x);}
                onCanceled: root.scrubbing=false
                onReleased: mouse => {
                    if(!root.scrubbing)return;
                    root.scrubbing=false;
                    if(root.seekEnabled)root.seekRequested(at(mouse.x));
                }''')

def main():
    d=OUT/'ui';d.mkdir(exist_ok=True)
    for name in ['Catalog.js','FileRequests.js','PlaybackSession.qml']:
        shutil.copyfile(UI/name,d/name)
    for k,f in [('PrrFrameSurface.qml',surface),('VideoPlaybackControls.qml',controls)]:
        path=d/k
        path.write_text(f((UI/k).read_text()))
        subprocess.run([ROOT/'.venv/bin/pyside6-qmlformat',path],check=True,stdout=subprocess.DEVNULL)
    print('UI candidate:',d)
if __name__=='__main__':main()
