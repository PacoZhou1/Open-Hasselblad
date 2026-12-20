.pragma library

function shape(v) {
    return !!v && v.schema===1 && v.hdrReady===true &&
        Number.isSafeInteger(v.serial) && v.serial>0 &&
        Number.isSafeInteger(v.generation) && v.generation>0 &&
        Number.isSafeInteger(v.frameIndex) && v.frameIndex>=0 &&
        v.width===972 && v.height===728 && v.basePrimaries==="P3-D65" &&
        v.baseGamma===2.2 && v.gainmapGamma===1 &&
        v.minimumGainmapValue===0 && v.maximumGainmapValue===4 &&
        v.capacityMin===0 && v.capacityMax===4 &&
        v.epsilonBase===0 && v.epsilonTarget===0 &&
        v.base==="base-"+v.serial+".ppm" && v.gain==="gain-"+v.serial+".ppm";
}
