"""Only our GUI resources. The 13b assets remain immutable."""
from pathlib import Path
import hashlib,tarfile
from menu_candidate import one,menu
G='/blackbox/x2v-native-20261011/gui-tracking-'

def double(s):
    place='        onDoubleClicked: (pt)=> {'
    part=Path(__file__).with_name('double.inc').read_text()
    s=one(s,place,part+place+'''
            if (acceptVideoDouble(pt)) return;''')
    pos='        onPressed: (pt)=> {'
    return one(s,pos,pos+'''
            // Do not obscure an accepted green box or invalidate pending feedback.
            if (touchVot.canPreview && (touchVot.ownsInput || votSingleTap.running) &&
                    isDoubleClick(pt)) return;''')

def assets(rel,ref,m,ui,sup,base,trial,d):
    # The project loader accepts one versioned UTF16 resource URI. Use a
    # separate copy in the trial directory; no changes to /system or 14a.
    src=G+base+'/'
    new=G+trial+'/'
    with tarfile.open(rel/ref['package']) as t:
        files={k.replace(src,new):t.extractfile('payload'+k).read()
               for k in m['files'] if k.startswith(src)}
        loader=t.extractfile('payload'+m['loader']).read()
    assert all(hashlib.sha256(v).hexdigest()==m['runtime'][k.replace(new,src)]
               for k,v in files.items())
    for name,v in menu(ui).items():
        files[new+name]=v.encode()
    live='X2VLiveViewImage.qml'
    files[new+live]=double(ui[live]).encode()
    a,b=[('gui-tracking-'+v).encode('utf-16le') for v in (base,trial)]
    local=d+'/libx2v_gui_motion_'+trial+'.so'
    files[local]=one(loader,a,b)
    assert one(files[local],b,a)==loader
    assert hashlib.sha256(loader).hexdigest()==m['runtime'][m['loader']]
    sup=one(sup,m['loader'],local)
    sup=one(sup,m['runtime'][m['loader']],hashlib.sha256(files[local]).hexdigest())
    sup=one(sup,'gui-tracking-'+base,'gui-tracking-'+trial)
    return sup,files
