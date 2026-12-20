"""C8 byte-only display delta. Leaves producer, photo fencing and SDR commands intact."""
from pathlib import Path

HERE=Path(__file__).resolve().parent

def one(s,a,b):
    if s.count(a)!=1:raise ValueError('C8 source drift '+repr(a))
    return s.replace(a,b)


ROOT_STATS='''    property bool sdrParked:false
    property int sdrParks:0
    property int sdrSkips:0
    property int sdrWakes:0
    property int sdrWakeMax:0
'''


def main(s):
    key='    property bool hdrTrial: false'
    s=one(s,key,ROOT_STATS+key)
    s=one(s,'prrMeter: root.prrMeter(), hdrMotion:',
        '''prrMeter: root.prrMeter(), sdrStandby:{active:root.sdrParked,parkCount:root.sdrParks,
                    held:root.sdrSkips,wakeCount:root.sdrWakes,wakeMaxMs:root.sdrWakeMax}, hdrMotion:''')
    i=s.index('                    id: prrFrames')
    j=s.index('                // H.264 clips:',i)
    t=s[i:j]
    t=one(t,'                    onWantChanged: next()\n',(HERE/'Standby.inc').read_text())
    t=one(t,'                        if (back.status === Image.Loading ||',
        '''                        if (canPark && !catchingUp && shown.status===Image.Ready &&
                            back.status!==Image.Loading) {
                            parked=true;
                            return;
                        }
                        if (back.status === Image.Loading ||''')
    assert t.count('asynchronous: true')==2
    t=t.replace('asynchronous: true','asynchronous: !prrFrames.catchingUp')
    return s[:i]+t+s[j:]


def surface(s):
    i=s.index('    function enterGap(why)')
    j=s.index('    Timer {\n        id:loading',i)
    s=s[:i]+(HERE/'Gap.inc').read_text()+s[j:]
    i=s.index('    // Only the previously displayed frame')
    j=s.index('    readonly property bool fresh:',i)
    s=s[:i]+'''    // No new frame can use this allowance. Only hold a frame whose
    // prior swap has been observed, in the same operation and timeline.
    readonly property bool bridgeFrame: !!front && confirmed && !!control && !!producer &&
        front.packet.motion===true && front.packet.serial===lastPresent &&
        control.aligned(front.packet) && producer.lastGeneration>=front.packet.generation &&
        producer.lastGeneration-front.packet.generation<=6
'''+s[j:]
    s=one(s,'        if (!confirmed) {confirmed=true;gap.stop();}', '''        if (!confirmed) {
            if (gap.running) {
                ++resumedCount;
                longestGap=Math.max(longestGap,Date.now()-gapStart);
            }
            confirmed=true;
            gap.stop();
        }''')
    s=one(s,'        lastAge=Date.now()-front.accepted;', '''        lastAge=Date.now()-front.accepted;
        if (snap.motion===true) {
            age.interval=Math.max(1,Math.min(270,340-lastAge));
            age.restart();
        }''')
    s=one(s,'            age:lastAge,phase:lastPhase,maxGap:s.maxGap,miss:s.miss,rewind:s.rewind,',
        '''            age:lastAge,phase:lastPhase,maxGap:s.maxGap,miss:s.miss,rewind:s.rewind,
            ageNow:front?Date.now()-front.accepted:-1,
            frontDelta:front&&producer?producer.lastGeneration-front.packet.generation:-1,
            expired:expiredCount,grace:graceCount,bridged:resumedCount,longestWait:longestGap,
            confirmed:confirmed,aligned:!!front&&control.aligned(front.packet),fresh:fresh,''')
    return s


def build(name,c8bytes):
    if name not in ('main.qml','C2Surface.qml'):return c8bytes
    return (main if name=='main.qml' else surface)(c8bytes.decode('utf8')).encode('utf8')
