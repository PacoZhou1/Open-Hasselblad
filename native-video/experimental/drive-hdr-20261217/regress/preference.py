"""Offline real Qt local I/O with the shipped FileRequests.js and tracker."""
from PySide6.QtCore import QUrl, qInstallMessageHandler
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtTest import QTest

from bundle import functions


def wait(ok):
    for _ in range(100):
        QTest.qWait(4)
        if ok():
            return
    raise RuntimeError('Qt file operation did not complete')


def run(files, tmp):
    tracker = files['VideoTouchTracking.qml']
    (tmp/'FileRequests.js').write_text(files['FileRequests.js'])
    props = tracker[tracker.index('    property int prefSerial:'):tracker.index('    property var ownArbitraryExpected:')]
    source = '''import QtQuick
import "FileRequests.js" as FileRequests
QtObject {
    id: root
    property int expectedSourcePid: 72
    property int accepted: 0
    function idle() { return !prefWriting && FileRequests.stats().busy===0; }
    function dispatch(event) { if (event.type==="preference_ack") accepted++; }
''' + props + functions(tracker, 'queuePreference pumpPreference') + '\n}'
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(source.encode(), QUrl.fromLocalFile(str(tmp/'Pref.qml')))
    if component.isError():
        raise RuntimeError([str(x) for x in component.errors()])
    results = {}
    for scenario in ('normal','dropped_put','lost_ack','replacement','superseded','same_pid_returns','changed_pid','initial_gap'):
        folder = tmp/scenario
        req, ack = folder/'vot-pref-request', folder/'vot-pref-ack'
        obj = component.create()
        if scenario=='initial_gap': obj.setProperty('expectedSourcePid',0)
        obj.setProperty('preferenceFileBase', folder.as_uri()+'/')
        if scenario not in ('dropped_put', 'same_pid_returns', 'changed_pid'):
            folder.mkdir()
        warnings = []
        previous = qInstallMessageHandler(lambda level, ctx, msg: warnings.append(msg.split(' (')[0].split(':')[0]))
        try:
            obj.queuePreference('intent' if scenario=='initial_gap' else 'arm',True)
            wait(obj.idle)
        finally:
            qInstallMessageHandler(previous)
        first_id = obj.property('prefId')
        row = dict(first_write_present=req.exists(), qt_reported_written=obj.property('prefWritten'),
                   warnings=warnings, retry_tick=None)
        folder.mkdir(exist_ok=True)
        if scenario in ('changed_pid', 'same_pid_returns'):
            obj.setProperty('expectedSourcePid',0)
        if scenario in ('superseded','replacement'):
            obj.queuePreference('intent',False)
            wait(obj.idle)
        wanted = obj.property('prefId')
        initial_stamp = req.stat().st_mtime_ns if req.exists() else None
        for tick in range(1,18):
            if tick==3 and scenario=='initial_gap': obj.setProperty('expectedSourcePid',72)
            if tick==5 and scenario in ('changed_pid','same_pid_returns'):
                assert not req.exists()
                obj.setProperty('expectedSourcePid',72 if scenario=='same_pid_returns' else 83)
            reply = first_id if scenario in ('superseded','replacement') else 'stale'
            if req.exists() and scenario not in ('lost_ack','superseded') and tick>=3:
                reply = req.read_text().split()[0]
            ack.write_text(reply+'\n')
            obj.pumpPreference()
            wait(obj.idle)
            if not row['first_write_present'] and row['retry_tick'] is None and req.exists():
                row['retry_tick']=tick
            if obj.property('accepted') or not obj.property('prefId'):
                break
        row.update(accepted=obj.property('accepted'), pending=bool(obj.property('prefId')),
                   request_preserved=req.exists() and req.read_text().split()[0]==wanted,
                   rewritten=initial_stamp is not None and req.stat().st_mtime_ns!=initial_stamp)
        if scenario in ('normal','replacement','initial_gap'):
            assert row['accepted']==1 and not row['pending'] and row['request_preserved']
            if scenario=='initial_gap' and 'property int prefRequestPid' in props:
                assert not row['first_write_present'] and row['retry_tick']==3
        elif scenario in ('lost_ack','superseded'):
            assert row['accepted']==0 and row['pending'] and not row['rewritten']
        elif scenario=='changed_pid':
            assert row['accepted']==0 and not req.exists()
        results[scenario] = row
        obj.deleteLater()
    engine.deleteLater()
    return results
