"""Prepare a rear playback layer behind SDR. Show only after a real ready swap."""
from c3 import swap

def build(name,prev):
    import refresh
    s=refresh.build(name,prev).decode()
    if name=='C2HdrWindow.qml':
        s=swap(s,'!!view && view.ready && view.visible','!!view && view.ready && view.visible && view.swaps>0')
        s=swap(s,'if (view && view.ready) view.requestUpdate();','if (view) view.requestUpdate();')
    elif name=='C2Surface.qml':
        # Start the regular window lifecycle while the foreground SDR stays
        # opaque. This causes output state to be sent to the native monitor.
        s=swap(s,'control.usable && ready &&','control.usable && (ready || (!swaps && imagesOK)) &&')
        s=swap(s,'        id: effect\n','        id: effect\n            visible: surface.ready\n')
        s=swap(s,'"/tmp/x2v-prr-hdr/card-"','"/tmp/x2v-c6-card-"')
    return s.encode()
