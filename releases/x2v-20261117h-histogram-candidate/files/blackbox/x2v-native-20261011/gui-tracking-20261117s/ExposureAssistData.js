.pragma library

// Change only the display axis. Redistribute bin mass by overlap in the
// original linear domain, rather than stretching a normalized curve or taking
// maxima. The source remains quantized to 256 bins; no new RAW precision is
// implied. RAW clipping decisions below never use this display transform.
// The axis is fixed. Compute overlap weights once, rather than exp() for
// every clock invalidation and every incoming producer frame.
function makeSoftAxisWeights(n) {
    var k=15, logRange=Math.log(1+k), weights=[];
    for (var j=0;j<n;j++) {
        var lo=(Math.exp(logRange*j/n)-1)/k, hi=(Math.exp(logRange*(j+1)/n)-1)/k;
        var start=Math.max(0,Math.floor(lo*n)), end=Math.min(n-1,Math.ceil(hi*n)-1), terms=[];
        for (var i=start;i<=end;i++) {
            var overlap=Math.max(0,Math.min(hi,(i+1)/n)-Math.max(lo,i/n));
            terms.push([i,overlap*n]);
        }
        weights.push(terms);
    }
    return weights;
}
var softAxisWeights = makeSoftAxisWeights(256);
function softLogBins(linear) {
    var weights=linear.length === 256 ? softAxisWeights : makeSoftAxisWeights(linear.length);
    var result=[], peak=0;
    for (var j=0;j<weights.length;j++) {
        var terms=weights[j], mass=0;
        for (var k=0;k<terms.length;k++) mass+=Number(linear[terms[k][0]])*terms[k][1];
        result.push(mass); peak=Math.max(peak,mass);
    }
    return {mass:result, peak:peak, axis:"raw_soft_log2_16"};
}

function displayHistogram(linear) {
    var b=softLogBins(linear), out=[];
    // A saturated endpoint can contain most samples. Linear peak scaling made
    // every remaining bin subpixel. Compress counts for display only; neither
    // the horizontal RAW axis nor the independent clipping counts change.
    for (var i=0;i<b.mass.length;i++) {
        var ratio=b.peak>0 ? Math.max(0,b.mass[i]/b.peak) : 0;
        out.push(Math.min(255,255*Math.log(1+255*ratio)/Math.log(256)));
    }
    return out;
}

function decode(raw, now, cache) {
    var no = {valid:false, highValid:false, lowValid:false,
              histogram:[], histogramAxis:"raw_soft_log2_16",
              high:[false,false,false], low:[false,false,false]};
    if (!raw || raw.schema !== 1 || raw.stage !== "RAW before WB and display gain") return no;
    if (!(raw.epoch_ms > 0) || Math.abs(now - raw.epoch_ms) > 1500 ||
        !(raw.sequence > 0) || !(raw.source_ts_us > 0)) return no;
    if (!Array.isArray(raw.histogram) || raw.histogram.length !== 256 ||
        !Array.isArray(raw.sample_count) || raw.sample_count.length !== 3 ||
        !Array.isArray(raw.clipped_count) || raw.clipped_count.length !== 3) return no;
    for (var i=0;i<256;i++)
        if (typeof raw.histogram[i] !== "number" || !isFinite(raw.histogram[i]) ||
            raw.histogram[i]<0 || raw.histogram[i]>255) return no;
    var high=[];
    for (var c=0;c<3;c++) {
        var n=raw.sample_count[c], clipped=raw.clipped_count[c];
        if (!(n>0) || !(clipped>=0) || clipped>n) return no;
        // Explicit coverage alarm: isolated hot pixels are not an area alarm.
        high.push(clipped/n >= 0.001);
    }
    // Freshness and payload validation still run on every clock tick. Keep
    // the display array identity stable for one immutable producer snapshot.
    var key=String(raw.pid)+":"+String(raw.sequence)+":"+String(raw.source_ts_us)+":"+String(raw.epoch_ms);
    var histogram;
    if (cache && cache.key === key && cache.histogram) histogram=cache.histogram;
    else {
        histogram=displayHistogram(raw.histogram);
        if (cache) { cache.key=key; cache.histogram=histogram; }
    }
    return {valid:true, highValid:raw.highlight_valid === true, lowValid:false,
            histogram:histogram, histogramAxis:"raw_soft_log2_16",
            high:high, low:[false,false,false]};
}

// Same balance as the stock light meter, copied from native AE output. The
// original photo property can be stale during an owned video session.
function decodeMeter(raw,now,enteredAt,baseAdjustment) {
    var no={valid:false,ev:0};
    if (!raw || raw.schema!==1 || raw.source!=="native AE still ev_bias" ||
        !(raw.pid>0) || !(raw.sequence>0) || !(raw.epoch_ms>0) ||
        Math.abs(now-raw.epoch_ms)>1000 || raw.epoch_ms<enteredAt ||
        typeof raw.ev!=="number" || !isFinite(raw.ev) || Math.abs(raw.ev)>32) return no;
    // Stock librcam converts float EV to signed Q8 by truncation; the camera
    // converts to 1/12-stop units with round-to-nearest, ties away from zero.
    // CameraObjectImpl::updateBalanceScale then subtracts Camera.ev_adj in M.
    var fixed=raw.ev<0 ? Math.ceil(raw.ev*256) : Math.floor(raw.ev*256);
    var scaled=fixed*12/256;
    var code=scaled<0 ? -Math.floor(-scaled+0.5) : Math.floor(scaled+0.5);
    var adjustment=typeof baseAdjustment==="number" && isFinite(baseAdjustment) ? baseAdjustment : 0;
    return {valid:true,ev:(code-adjustment)/12};
}
