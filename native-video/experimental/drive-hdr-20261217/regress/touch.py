"""Exercise the actual offscreen Qt components, no synthesized mouse API."""
from PySide6.QtCore import QPoint, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest


def view(tmp, name, source):
    path = tmp/name
    path.write_text(source)
    win = QQuickView()
    win.setSource(QUrl.fromLocalFile(str(path)))
    if win.errors():
        raise RuntimeError([str(e) for e in win.errors()])
    if QGuiApplication.platformName() != 'offscreen':
        raise RuntimeError("offscreen only")
    win.show()
    QTest.qWait(55)
    return win,win.rootObject()


def finger(win):
    dev = QTest.createTouchDevice()
    def send(action, x, y):
        event = QTest.touchEvent(win, dev, False)
        getattr(event,action)(0,QPoint(x,y),win)
        event.commit()
        QTest.qWait(22)
    return send
