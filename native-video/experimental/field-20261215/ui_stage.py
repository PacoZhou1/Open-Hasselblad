"""Apply the opt-in photo action only to the Z6 experimental section."""
import json,tarfile,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
WORK=ROOT/'local-verification/next-20261215/device'
P=ROOT/'releases/x2v-20261215z6-boot'
M=json.loads((P/'manifest.json').read_text())
def one(s,key,v):
    assert s.count(key)==1,(key,s.count(key))
    return s.replace(key,v)
def settings(s):
    s=one(s,'    property bool autoPhocus:', '''    property bool sixAvailable: false
    property bool sixPhoto: false
    property bool sixConfirm: false
    signal sixRequested()
    property bool autoPhocus:''')
    s=one(s,'if (!visible) { durationOpen','if (!visible) { sixConfirm=false; durationOpen')
    s=one(s,'if (!editable) { durationOpen','if (!editable) { sixConfirm=false; durationOpen')
    s=s.replace('index === 9','index === 10').replace('index !== 9','index !== 10')
    s=one(s,'"USB 自动联机", "录像状态"','"USB 自动联机", "4 亿像素合成", "录像状态"')
    s=one(s,'                height: 94\n                readonly property bool openable:', '''                height: 94
                visible: index !== 9 || root.sixAvailable
                readonly property bool openable:''')
    s=one(s,'index === 1 || index === 3 || index === 4','index === 1 || index === 3 || index === 4 || (index === 9 && root.sixPhoto)')
    s=one(s,'text: !root.chosen ?', 'text: index === 9 ? (root.sixPhoto ? "六张 RAW" : "仅拍照模式") : !root.chosen ?')
    s=one(s,'index === 10 ? (profiles', 'index === 9 && !root.sixPhoto ? "#888" : index === 10 ? (profiles')
    s=one(s,'else if (index === 8) root.togglePhocus();','''else if (index === 8) root.togglePhocus();
                        else if (index === 9 && root.sixPhoto) root.sixConfirm = true;''')
    assert s.rstrip().endswith('}')
    return s.rstrip()[:-1]+(HERE/'six-confirm.inc.qml').read_text()
