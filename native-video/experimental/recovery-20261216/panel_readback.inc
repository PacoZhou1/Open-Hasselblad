
    // Captures ONLY the transient video card, never the underlying photo.
    // A separate swap is required first. This render is not panel luminance.
    Timer {
        interval: 430
        running: !card.retired && card.loadedSwaps > 0 && card.allowed
        repeat: false
        onTriggered: {
            if (!card.allowed || card.invalid || !card.loaded || !card.visible) return;
            var index = card.pair.serial;
            var dest = "/tmp/x2v-hdr-probe/card-"+index+".png";
            var ok = card.grabToImage(function(out) {
                if (!card.retired && card.allowed && card.loaded && card.pair.serial===index)
                    console.info("X2V_HDR_READ", index, out.saveToFile(dest));
            });
            console.info("X2V_HDR_GRAB", index, ok);
        }
    }
