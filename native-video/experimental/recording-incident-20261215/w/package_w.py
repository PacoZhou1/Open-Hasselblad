"""Unpublished W package. S rollback path; T receiver guard and V presentation."""
from make_receiver import OUT,HERE,sha
import sys
sys.path.insert(0,str(HERE.parent/'v'))
import package_v as v
import package_t as t
V='20261215w'
source=t.payload
def edit(name,b):
    b=v.adapt(name,b)
    if name!='main.qml':return b
    s=b.decode()
    # During the first second the supervisor can still say "starting".
    # Receipt progression is the written count of this exact same sequence.
    s=t.one(s,'                root.firstCount=n','''                root.clockWritten=Math.max(root.clockWritten,n)
                root.firstCount=n''')
    s=t.one(s,'if (v.phase!=="recording" && v.phase!=="finalizing") clockWritten=0',
            'if (v.phase!=="starting" && v.phase!=="recording" && v.phase!=="finalizing") clockWritten=0')
    s=t.one(s,'        clockWritten=written\n        stopDisplayClock()',
            '        clockWritten=Math.max(clockWritten,written)\n        stopDisplayClock()')
    # The first receipt can be withdrawn while still in a startup state.
    s=t.one(s,'    function endFirst(){\n','''    function endFirst(){
        if(rec.phase!=="recording" && rec.phase!=="finalizing")clockWritten=0
''')
    return s.encode()
def payload():
    files,m=source()
    for k in list(files):
        if k.startswith('/blackbox/'):files[k]=edit(t.Path(k).name,files[k])
    for k in m['runtime']:
        if k in files:m['runtime'][k]=t.sha(files[k])
    stub=m['stub']
    files[stub]=('#!/system/bin/sh\nif ! sha256sum -c - >/dev/null 2>&1 <<\'X2V_FILES\'\n'+t.hashes(m['runtime'])+
        'X2V_FILES\nthen\n    exec /system/bin/sh '+t.M['stub']+'\nfi\nexec /system/bin/sh '+m['supervisor']+'\n').encode()
    m['files']={k:t.sha(b) for k,b in files.items()}
    return files,m

def main():
    t.V=V;t.G=t.G.replace('20261215t',V);t.R=t.R.replace('20261215t',V)
    t.OUT=OUT;t.payload=payload
    t.main()
if __name__=='__main__':main()
