"""Reuse the pinned desktop adapters from the gyro UI review."""
from candidate import ROOT,OUT
import subprocess
tool=ROOT/'local-verification/gyro-export-20261117b/check_menu.py'
src=tool.read_text()
src=src[:src.index('HERE = ')]+"HERE = Path("+repr(str(OUT))+")\nROOT = Path("+repr(str(ROOT))+")\nSIM=ROOT/'native-video/simulator'\nSOURCE=HERE/'ui'\n"+src[src.index('sys.path.insert(0, str(SIM))'):]
src=src.replace("gyroExportEnabled","autoPhocus").replace("GyroExport","AutoPhocus")
src=src.replace('settings.toggleAutoPhocus()', 'settings.togglePhocus()')
src=src.replace('stock desktop adapters; native capture worker verified separately',
                'stock desktop adapters; USB hardware not tested')
src=src.replace("menu-export-","usb-").replace("round(7 * 94", "round(8 * 94")
src=src.replace('view.grabFramebuffer().save(str(HERE / \'usb-on.png\'))',"""
assert not menu.property('gyroExportEnabled') and not menu.property('histogramEnabled')
view.grabFramebuffer().save(str(HERE / 'usb-on.png'))
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(875,y))
QTest.qWait(80)
assert not menu.property('autoPhocus')
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(875,y))
QTest.qWait(80)
assert menu.property('autoPhocus')
""")
probe=OUT/'render-menu.py'
probe.write_text(src)
subprocess.run([str(ROOT/'.venv/bin/python'),'-B',str(probe)],check=True)
