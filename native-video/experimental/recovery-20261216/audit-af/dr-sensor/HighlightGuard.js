// Pure QML/JS module. Call only on delivery of the existing RAW histogram.
// No timers, IO, metadata edits, exposure calls or singleton mutable state.
// Aggregate histograms describe colour coverage, never spatial coincidence.
function guardMeasure(n, clipped, floor, mass) {
    var hi=[],lo=[],rawHigh=[],rawLow=[],maxCount=0,top=0,second=0,foot=0;
    for (var c=0;c<3;++c) {
        var h=clipped[c]/n[c], b=floor[c]/n[c];
        hi.push(h); lo.push(b);
        rawHigh.push(h>=0.001); rawLow.push(b>=0.01); // B5 overlay thresholds
        if (h>top) { second=top; top=h; }
        else if (h>second) second=h;
        foot=Math.max(foot,b);
        maxCount=Math.max(maxCount,clipped[c]);
    }
    var total=n[0]+n[1]+n[2], bottom=0, tail=0, median=-1, sum=0;
    for (var j=0;j<256;++j) {
        sum+=mass[j];
        if (j<4) bottom+=mass[j];
        if (j>=224) tail+=mass[j];
        if (median<0 && 2*sum>=total) median=j;
    }
    // Last 1/8 of *linear* codes excluding actual clipped hits, not log bars.
    var near=(tail-clipped[0]-clipped[1]-clipped[2])/total;
    var dark=bottom/total;
    // Trial steps, not a claim about the intensity above a clamped sample.
    // One bin in a 122x91 lattice is ~0.009% of R/B, half that for G.
    var step=0,reason="clear";
    if (!maxCount) reason=near>=0.01?"near-only":"clear";
    else if (maxCount<=3) reason="isolated";
    else if (top<0.001) reason="sparse";
    else if (top<0.0025 || (second<0.0025 && near<0.001 && top<0.01)) reason="small-area";
    else {
        // Require the same area floor on a second colour before escalating.
        // A thin edge can alias with every 32nd row (lake sample 10).
        reason=second>=0.0025?"multi-channel":"single-channel";
        step=1;
        if ((second>=0.0025 && top>=0.0075) || top>=0.025) step=2;
        if (second>=0.005 && top>=0.02 && near>=0.0025) step=3;
    }
    // Cost of lowering capture exposure: near-floor detail cannot be
    // protected by subsequently raising metadata gain. Bound the trial.
    var cap=3;
    if (foot>=0.10 || dark>=0.45 || median<6) cap=0;
    else if (foot>=0.05 || dark>=0.25 || median<10) cap=1;
    else if (foot>=0.01 || dark>=0.15 || median<16) cap=2;
    var trial=Math.min(cap,step);
    return {high:rawHigh,low:rawLow,clipFraction:hi,floorFraction:lo,
            nearFraction:near,darkFraction:dark,medianBin:median,reason:reason,
            shadowCapped:step>cap,capThirds:cap,rawThirds:step,trialThirds:trial};
}

function guardInt(v) {
    return Number.isInteger(v) && v>0 && v<=9007199254740991;
}
function guardVector(v,n) { return Array.isArray(v) && v.length===n; }
function guardOff(why) { return {valid:false,reason:why,advice12:0}; }

function guardInput(raw,now,run,display) {
    if (!run || run.running!==true || !guardInt(now) || !guardInt(run.beganMs) ||
        !guardInt(run.pid) || !raw || raw.pid!==run.pid || raw.fps!==run.fps ||
        [24,25,30,50].indexOf(raw.fps)<0 || !display || display.valid!==true ||
        display.highValid!==true || display.lowValid!==true) return "inactive";
    if (raw.schema!==1 || raw.stage!=="RAW before WB and display gain" ||
        raw.coverage!=="32x32 Bayer-cell grid" ||
        raw.clip_stage!=="ProRes RAW production normalization" ||
        raw.highlight_valid!==true || raw.shadow_valid!==true ||
        raw.hist_fused_active!==true || raw.hist_sample_fused!==true ||
        raw.hist_generation!==run.pid || raw.hist_sample_generation!==raw.hist_generation ||
        !guardInt(raw.hist_sample_frame_id) || !guardInt(raw.source_ts_us) ||
        !guardInt(raw.hist_sample_monotonic_ns) || !guardInt(raw.sequence) ||
        raw.hist_sample_source_us!==raw.source_ts_us || !guardInt(raw.epoch_ms) ||
        raw.hist_sample_epoch_ms!==raw.epoch_ms ||
        Math.floor(raw.hist_sample_monotonic_ns/1e6)!==raw.uptime_ms) return "identity";
    if (raw.epoch_ms<run.beganMs || now<raw.epoch_ms || now-raw.epoch_ms>900) return "expired";
    if (!Number.isFinite(raw.black) || raw.black<512 || raw.white-raw.black<1024 ||
        raw.white!==64681 || raw.clip_source_code!==64688 ||
        !guardVector(raw.sample_count,3) || !guardVector(raw.clipped_count,3) ||
        !guardVector(raw.floor_count,3) || !guardVector(raw.raw_max,3) ||
        !guardVector(raw.raw_mass,256) || !guardVector(display.high,3) ||
        !guardVector(display.low,3)) return "shape";
    var n=[11102,22204,11102],bottom=0,top=0,total=0;
    for (var c=0;c<3;++c) {
        var hi=raw.clipped_count[c],lo=raw.floor_count[c],peak=raw.raw_max[c];
        if (raw.sample_count[c]!==n[c] || !Number.isInteger(hi) || !Number.isInteger(lo) ||
            hi<0 || lo<0 || hi+lo>n[c] || !Number.isInteger(peak) || peak<0 ||
            peak>65535 || (peak>=raw.clip_source_code)!==(hi>0) ||
            display.high[c]!== (hi/n[c]>=0.001) || display.low[c]!== (lo/n[c]>=0.01))
            return "channel";
        bottom+=lo; top+=hi;
    }
    for (var j=0;j<256;++j) {
        var bin=raw.raw_mass[j];
        if (!Number.isInteger(bin) || bin<0 || bin>44408) return "mass";
        total+=bin;
    }
    return total===44408 && raw.raw_mass[0]===bottom && raw.raw_mass[255]>=top ? "" : "mass";
}

// Do not call from a timer: accept one existing delivery. A repeated delivery
// cannot supply a second vote. New recording/session => no inherited votes.
function guardVote(m,prior) {
    var overlap=false;
    if (prior) for (var c=0;c<3;c++) {
        // Hysteresis on entry. Two nominal counting errors above 0.25%
        // to start; ordinary 0.25% to sustain. This is a guard band, not
        // a confidence interval for spatially correlated image samples.
        var n=c===1 ? 22204 : 11102;
        var area=0.0025+(prior.advice12<0 ? 0 : 2*Math.sqrt(0.0025*0.9975/n));
        if (prior.clipFraction[c]>=area && m.clipFraction[c]>=area) overlap=true;
    }
    m.strongVotes=m.trialThirds>=2 ? Math.min(5,1+(overlap ? prior.strongVotes : 0)) : 0;
    var thirds=overlap ? Math.min(m.trialThirds,prior.trialThirds,1-prior.advice12/4) : 0;
    // One more observation for marginal, single-colour highlights only.
    m.areaVotes=overlap ? Math.min(3,prior.areaVotes+1) : 1;
    if (thirds===1 && prior.advice12===0 && m.reason==="single-channel" &&
        Math.max(m.clipFraction[0],m.clipFraction[1],m.clipFraction[2])<0.005 &&
        m.areaVotes<3) thirds=0;
    // With shadow pressure, wait ~1 s before escalating beyond a first trial.
    // A lower cap, cleared highlights or invalid identity still win immediately.
    if (thirds>=2 && m.capThirds===2 && m.strongVotes<5 && prior.advice12>-8) thirds=1;
    return thirds>0 ? -4*thirds : 0;
}

function guardAccept(raw,now,run,display,prior) {
    var bad=guardInput(raw,now,run,display);
    if (bad) return guardOff(bad);
    var id=raw.hist_sample_frame_id,ns=raw.hist_sample_monotonic_ns;
    var same=prior && prior.valid && prior.pid===run.pid && prior.beganMs===run.beganMs &&
             prior.fps===run.fps;
    if (same) {
        if (raw.sequence===prior.sequence && id===prior.frame &&
            raw.source_ts_us===prior.sourceUs && ns===prior.monoNs && raw.epoch_ms===prior.epochMs)
            return prior;
        if (id<=prior.frame || raw.sequence<=prior.sequence ||
            raw.source_ts_us<=prior.sourceUs || ns<=prior.monoNs ||
            raw.epoch_ms<prior.epochMs) return guardOff("out-of-order");
        // Long gaps, clock discontinuities and transitions require new votes.
        var us=raw.source_ts_us-prior.sourceUs;
        same=us>=150000 && us<=950000 && ns-prior.monoNs<=950000000 &&
             raw.epoch_ms-prior.epochMs<=950 &&
             Math.abs(us-(id-prior.frame)*1e6/run.fps)<50000;
    }
    var m=guardMeasure(raw.sample_count,raw.clipped_count,raw.floor_count,raw.raw_mass);
    m.advice12=guardVote(m,same ? prior : null);
    m.valid=true; m.pid=run.pid; m.fps=run.fps; m.beganMs=run.beganMs;
    m.frame=id; m.sequence=raw.sequence; m.monoNs=ns;
    m.sourceUs=raw.source_ts_us; m.epochMs=raw.epoch_ms;
    return m;
}

// Bind to the already existing exposure tick; no separate clock.
// Negative 1/12 EV units relative to *this capture*, never a cumulative command.
function guardCurrent(state,now,run) {
    return state && state.valid && run && run.running===true &&
           state.pid===run.pid && state.beganMs===run.beganMs && state.fps===run.fps &&
           guardInt(now) && now>=state.epochMs && now-state.epochMs<=900 ?
           state : guardOff("expired");
}
