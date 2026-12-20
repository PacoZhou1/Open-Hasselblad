    // The player only acknowledges POST after applying a command.
    // URLs may repeat, so a clip path alone must never identify a request.
    property int operationEpoch: 0
    property bool waitingForPosition: false
    property bool posting: false
    property int commandDeadlineMs: 4000

    Timer {
        id: deadline
        interval: root.commandDeadlineMs
        repeat: false
        onTriggered: root.commandFailed("回放响应超时")
    }
    function retire() {
        ++operationEpoch;
        deadline.stop();
        waitingForPosition = false;
        posting = false;
    }
    function commandFailed(message) {
        retire();
        poll.stop();
        if (closing) {
            session.pendingOpenId = "";
            publish("idle");
        } else {
            publish("error", {error:message});
        }
    }
    function post(command, body, errorText) {
        retire();
        var serial = operationEpoch;
        activeRequest = command.requestId;
        waitingForPosition = command.op === "seek";
        posting = true;
        deadline.restart();
        sendCmd(body + "\n", function (status) {
            if (serial !== root.operationEpoch || !root.posting ||
                command.sessionId !== root.activeSession || command.requestId !== root.activeRequest) return;
            if (status < 200 || status >= 300) {
                root.commandFailed(errorText);
                return;
            }
            root.posting = false;
            root.waitingForPosition = false;
            if (root.closing) {
                root.retire();
                root.publish("idle");
                return;
            }
            poll.restart();
            root.pollState();
        });
    }
    function handle(command) {
        if (command.op === "open") {
            retire();
            poll.stop();
            frameUrl = "";
            activeSource = "";
            if (!new RegExp(accept, "i").test(String(command.source))) { activeSession = -1; return; }
            activeSession = command.sessionId;
            activeRequest = command.requestId;
            sequence = 0;
            closing = false;
            activeSource = command.source;
            lastGeneration = -1;
            if (!operational) { publish("error", { error: "解码器未连接" }); return; }
            publish("loading");
            post(command, "open " + command.source, "无法打开 ProRes RAW 解码器");
        } else if (command.sessionId === activeSession && command.op === "stop") {
            closing = true;
            poll.stop();
            activeSource = "";
            frameUrl = "";
            post(command, "stop", "无法停止播放");
        } else if (command.sessionId === activeSession && !closing && activeSource) {
            if (command.op === "seek" && isFinite(command.seconds))
                post(command, "seek " + Math.round(command.seconds * 1000) + " " + activeSource, "跳转失败");
            else if (command.op === "pause" || command.op === "resume")
                post(command, command.op, "无法切换播放状态");
        }
    }

