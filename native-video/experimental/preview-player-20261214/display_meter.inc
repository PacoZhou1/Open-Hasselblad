    // Lab only: measure requested generations, texture load completions and
    // distinct generations seen by a swap callback, not physical panel scanout.
    property bool testPrr:false
    property int testRead:0
    property int testLoaded:0
    property int testChanged:0
    property int testSwaps:0
    property int testPresented:0
    property int testLatest:0
    property int testImageErrors:0
    property double testStart:0
    property double testFirst:0
    property double testLast:0
    property double testMaxGap:0
    property bool testFast:false
    function playTest(fast){
        if (rec.busy || rec.usbHold || playbackController.active || !playbackController.canOpen) return
        var items=playbackController.clips
        for(var j=0;j<items.length;++j) {
            if(items[j].source!=="/mnt/media_rw/ssd/X2V_RAW/X2V_PRR_20261214_091436.mov") continue
            testRead=testLoaded=testSwaps=testPresented=testChanged=testImageErrors=testLatest=0
            testFirst=testLast=testMaxGap=0
            testStart=Date.now()
            testFast=fast
            testPrr=true
            videoGallery.visible=true
            playbackController.open(items[j].id)
            return
        }
        root.uiLog("qa_no_test_clip",{})
    }
    Connections {
        target: root
        enabled: root.testPrr && videoGallery.visible
        function onFrameSwapped(){
            if(!root.testPrr || !root.testLatest || root.testLatest===root.testPresented) return
            var t=Date.now()
            if(!root.testFirst) root.testFirst=t
            else root.testMaxGap=Math.max(root.testMaxGap,t-root.testLast)
            root.testLast=t
            root.testSwaps++
            root.testPresented=root.testLatest
        }
    }
    Connections {
        target: rgbSurface
        function onFrameUrlChanged() { if(root.testPrr && rgbSurface.frameUrl)root.testRead++ }
    }
    function meter(){
        return {requested:testRead,loaded:testLoaded,swaps:testSwaps,last:testPresented,
            errors:testImageErrors,firstMs:testFirst ? testFirst-testStart : -1,
            playMs:testLast-testFirst,maxGapMs:testMaxGap,phase:playbackController.phase,
            generation:rgbSurface.lastGeneration,sourceOk:rgbSurface.activeSource.endsWith("091436.mov"),
            visible:videoGallery.visible,fast:testFast}
    }
