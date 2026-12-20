.pragma library

// Only known local files in a single immutable publication, never arbitrary URLs.
function parse(text) {
    var v;
    if (!text || text.length > 1024) return null;
    try { v = JSON.parse(text); } catch (e) { return null; }
    if (!v || v.schema !== 1 || !Number.isSafeInteger(v.serial) || v.serial < 1 ||
        !Number.isSafeInteger(v.frameIndex) || v.frameIndex < 0 ||
        v.hdrReady !== true || v.basePrimaries !== "P3-D65" ||
        v.width !== 972 || v.height !== 728 || v.baseGamma !== 2.2 ||
        v.gainmapGamma !== 1 || v.minimumGainmapValue !== 0 || v.maximumGainmapValue !== 4 ||
        v.epsilonBase !== 0 || v.epsilonTarget !== 0 ||
        v.capacityMin !== 0 || v.capacityMax !== 4 ||
        v.base !== "base-" + v.serial + ".ppm" || v.gain !== "gain-" + v.serial + ".ppm" ||
        v.sdr !== "sdr-" + v.serial + ".ppm") return null;
    return v;
}
