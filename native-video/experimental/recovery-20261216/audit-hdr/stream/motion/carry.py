"""Optional: avoid an SDR flash during a short, valid native table handover."""
from motion_window import one


def build(name,data):
    if name!='C2Surface.qml':
        return data
    q=data.decode('utf-8')
    q=one(q,'    readonly property bool fresh: !!front && !!control && !expiring && control.recent(front.packet)',
          '''    property int handoffSerial: 0
    // Only the previously displayed frame may bridge a native LUT change.
    // The original 180 ms age timer and all timeline checks still apply.
    readonly property bool bridgeFrame: !!front && !!control && !!producer &&
        front.packet.motion===true && front.packet.serial===handoffSerial &&
        front.packet.serial===lastPresent && control.aligned(front.packet) &&
        producer.lastGeneration>=front.packet.generation &&
        producer.lastGeneration-front.packet.generation<=8
    readonly property bool fresh: !!front && !!control && !expiring &&
        (control.recent(front.packet) || bridgeFrame)''')
    q=one(q,'                refreshLog("retain");',
          '''                if (frontReady && front.packet.motion===true && front.packet.serial===lastPresent)
                    handoffSerial=lastPresent;
                refreshLog("retain");''')
    return q.encode('utf-8')
