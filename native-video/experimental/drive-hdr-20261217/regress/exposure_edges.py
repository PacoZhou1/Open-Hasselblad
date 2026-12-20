"""Optional D2 QML display transform. Keep RAW samples and RGB alarms intact."""
from receipts import once


def decoder(s):
    s = once(s, '''function softLogBins(linear) {
    var weights=linear.length === 256 ? softAxisWeights : makeSoftAxisWeights(linear.length);
    var result=[], peak=0;''', '''// Keep the actual floor and actual saturation out of the interior axis.
// 255 linear bins (1..255) -> 254 log bins. The portion of bin 255
// below the production clip code stays in the rightmost interior bin.
function makeInteriorWeights() {
    var weights=[], lo=1;
    for (var j=1;j<=254;j++) {
        var hi=j===254 ? 256 : 1+255*(Math.exp(Math.log(16)*j/254)-1)/15;
        var terms=[];
        for (var i=Math.floor(lo);i<hi;i++)
            terms.push([i,Math.min(hi,i+1)-Math.max(lo,i)]);
        weights.push(terms);
        lo=hi;
    }
    return weights;
}
var interiorWeights=makeInteriorWeights();
function softLogBins(linear, clipped) {
    var split=Number.isInteger(clipped);
    var weights=split ? interiorWeights : linear.length === 256 ? softAxisWeights : makeSoftAxisWeights(linear.length);
    var result=[], peak=0;
    if (split) {
        linear=linear.slice();
        linear[255]-=clipped;
        result.push(linear[0]);
        peak=Math.max(linear[0],clipped);
    }''')
    s = once(s, '    return {mass:result, peak:peak, axis:"raw_soft_log2_16"};', '''    if (split) result.push(clipped);
    return {mass:result, peak:peak, axis:split ? "raw_edges_log2_16" : "raw_soft_log2_16"};''')
    s = once(s, '''function displayHistogram(linear) {
    var b=softLogBins(linear), out=[];''', '''function displayHistogram(linear, clipped) {
    var b=softLogBins(linear,clipped), out=[];''')
    s = once(s, '    var histogram;\n', '''    var split=useMass && hasFloor;
    var histogram;
''')
    s = once(s, 'histogram=displayHistogram(useMass ? raw.raw_mass : raw.histogram);',
             'histogram=displayHistogram(useMass ? raw.raw_mass : raw.histogram,split ? clippedTotal : undefined);')
    s = once(s, '(useMass ? raw.raw_mass[255]>0 : clippedTotal>0)',
             '(useMass && !split ? raw.raw_mass[255]>0 : clippedTotal>0)')
    return once(s, 'histogram:histogram, histogramAxis:"raw_soft_log2_16",',
                'histogram:histogram, histogramAxis:split ? "raw_edges_log2_16" : "raw_soft_log2_16",')


def overlay(s):
    s = once(s, '                for (var x=0;x<width;x++) {', '''                var split=n===256 && width>2 && root.histogramAxis==="raw_edges_log2_16";
                for (var x=0;x<width;x++) {''')
    return once(s, '                    for (var k=begin;k<end && k<n;k++)', '''                    // A saturated sample has its own final pixel, even at
                    // 160 px. The first pixel is the first linear bin only.
                    if (split) {
                        if (x===0) { begin=0;end=1; }
                        else if (x===width-1) { begin=n-1;end=n; }
                        else {
                            begin=1+Math.floor((x-1)*(n-2)/(width-2));
                            end=1+Math.floor(x*(n-2)/(width-2));
                        }
                    }
                    for (var k=begin;k<end && k<n;k++)''')


TRANSFORMS = {'ExposureAssistData.js': decoder, 'ExposureAssistOverlay.qml': overlay}
