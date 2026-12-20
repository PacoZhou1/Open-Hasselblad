"""Apply after play_audit: releasing a deck must not reopen it after exit."""
from play_audit import one


def session(s):
    return one(s, '''            var next = pendingOpenId;
            pendingOpenId = "";
            if (next) Qt.callLater(function () { root.open(next); });''',
               '''            // Keep the intent cancellable until the queued event runs.
            var next = pendingOpenId, released = requestId;
            if (next) Qt.callLater(function () {
                if (root.active || root.requestId !== released || root.pendingOpenId !== next) return;
                root.pendingOpenId = "";
                root.open(next);
            });''')


def gallery(s):
    return one(s, 'if (!visible && session.active) session.stop();',
               'if (!visible && session) session.stop();')


TRANSFORMS = {"PlaybackSession.qml": session, "VideoGallery.qml": gallery}
