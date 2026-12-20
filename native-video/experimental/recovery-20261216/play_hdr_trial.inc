
                else if (/^hv(Enable|Read|Off|Pause|Resume|End|Seek|Clip)[0-9]{1,9}$/.test(cmd)) {
                    var verb=cmd.replace(/[0-9]+$/,""),arg=+cmd.slice(verb.length),ok=false;
                    if (verb==="hvOff") {
                        root.hdrTrial=false;
                        root.hdrReadback=false;
                        ok=true;
                    } else if (recorder.videoMode && rec.session==="up" &&
                            (rec.phase==="idle" || rec.phase==="saved" || rec.phase==="ready") &&
                            !modeTransition.active && !root.settingsOpen && !root.shutterAwait &&
                            !rec.usbHold && !root.sixWaiting) {
                        if (verb==="hvEnable" || verb==="hvRead") {
                            if (!playbackController.active) {
                                root.hdrReadback=(verb==="hvRead");
                                root.hdrTrial=true;
                                ok=true;
                            }
                        } else if (verb==="hvClip" && !playbackController.active && videoGallery.visible) {
                            var clipName="X2V_PRR_20261216_"+arg;
                            if (playbackController.clipIndex(clipName)>=0 && playbackController.canOpen)
                                ok=playbackController.open(clipName);
                        } else if (videoGallery.visible && playbackController.active) {
                            if ((verb==="hvPause" && playbackController.canPause) ||
                                (verb==="hvResume" && playbackController.canResume)) ok=playbackController.togglePlayback();
                            if (verb==="hvEnd") ok=playbackController.stop();
                            if (verb==="hvSeek" && playbackController.canSeek) ok=playbackController.seek(arg/1000);
                        }
                    }
                    root.uiLog("hdr_video_test",{cmd:cmd,phase:rec.phase,ok:!!ok,play:playbackController.phase});
                }
