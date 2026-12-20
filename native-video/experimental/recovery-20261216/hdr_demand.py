"""Ask the original owner for a LUT, never supply an invented panel table."""
import c3

def build(name,source):
    data=c3.build(name,source)
    if name=='StreamPair.js':return data
    text=data.decode()
    if name=='C2Surface.qml':
        # On the X2D II "no table while idle" has the literal '-' URL.
        # Only allow this pre-request state, never use it as a rendered LUT.
        text=c3.swap(text,'readonly property bool canWarm: imagesOK && invalidated &&',
        '''readonly property bool noTableYet: !Constants.hdrRendering &&
            !control.owned && String(Constants.lutNone)==="image://lutstore/-" &&
            String(Constants.hdrFullsizeLut)===String(Constants.lutNone)
    readonly property bool canWarm: imagesOK && (invalidated || noTableYet) &&''')
        text=c3.swap(text,'readonly property bool ready: imagesOK &&',
                     '''readonly property bool ready: imagesOK && !invalidated &&
        String(Constants.hdrFullsizeLut)!==String(Constants.lutNone) &&''')
    else:
        text=c3.swap(text,'view.assets("warm-invalidated");','view.assets("request-table");')
    return text.replace('X2V_C3_','X2V_C4_').encode()
