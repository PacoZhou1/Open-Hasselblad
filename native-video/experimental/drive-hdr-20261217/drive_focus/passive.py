"""Only paint over the stock content; never replace stock button bindings."""
from pathlib import Path

def passive(qml):
    key = '    property Item driveExtra: null'
    assert qml.count(key)==1
    before, old = qml.split(key)
    old, after = old.split('    function chooseVideoMode(',1)
    assert 'property: "width"' in old and 'property: "symbol"' in old and 'property: "active"' in old
    if 'property var stillDrive:' in qml:
        mode = 'root.videoDrive || root.sixSelected'
        icon = 'root.sixSelected ? "assets/x2v_drive_six.png" : "assets/x2v_drive_video.png"'
    else:
        mode = 'root.videoDrive'
        icon = '"assets/x2v_drive_video.png"'
    face = (Path(__file__).with_name("face.inc").read_text()
            .replace("@SPECIAL@",mode).replace("@GLYPH@",icon))
    qml = before + face + '\n    function chooseVideoMode(' + after
    qml = qml.replace('import QtQuick\n','import QtQuick\nimport com.hasselblad.constants\n',1)
    qml = qml.replace('driveExtra = null; ', '')
    a = qml.index('        var parts = control && control.extraContent;')
    b = qml.index('        attachDrive(drive);',a)
    qml = qml[:a]+qml[b:]
    assert not any(s in qml for s in ('driveExtra','Binding {','property: "width"', 'property: "symbol"'))
    return qml
