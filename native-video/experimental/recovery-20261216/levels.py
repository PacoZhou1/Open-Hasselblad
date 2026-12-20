"""Keep the RAW grid and acquisition thread unchanged; export counts in the polling thread."""
from switch import one
def publish(s):
    s=one(s,r'\"shadow_valid\":false,',r'\"shadow_valid\":%s,\"floor_count\":[%u,%u,%u],')
    s=one(s,'            data.count[0], data.count[1], data.count[2],','''            data.high_valid && atomic_load(&tools_stats_prr) ? "true" : "false",
            data.bins[0][0],data.bins[1][0],data.bins[2][0],
            data.count[0], data.count[1], data.count[2],''')
    return one(s,'    fputs("]",f); fused_hist_write_fields',r'''    fputs("],\"raw_mass\":[",f);
    for (int j=0;j<256;j++)
        fprintf(f,"%s%u",j?",":"",data.bins[0][j]+data.bins[1][j]+data.bins[2][j]);
    fputs("]",f); fused_hist_write_fields''')

def decoder(s):
    s=one(s,'    var high=[];', '''    var high=[], low=[false,false,false], total=0;
    var useMass=raw.raw_mass!==undefined;
    if (useMass && (!Array.isArray(raw.raw_mass) || raw.raw_mass.length!==256)) return no;
    var hasFloor=raw.shadow_valid===true && raw.highlight_valid===true &&
        Array.isArray(raw.floor_count) && raw.floor_count.length===3 &&
        Number.isFinite(raw.black) && raw.black>=512 && raw.white-raw.black>=1024 &&
        raw.clip_stage==="ProRes RAW production normalization";
    var bottom=0, clippedTotal=0;''')
    s=one(s,'        if (!(n>0) || !(clipped>=0) || clipped>n) return no;', '''        if (!Number.isInteger(n) || n<1 || n>22204 || !Number.isInteger(clipped) || clipped<0 || clipped>n) return no;
        total+=n; clippedTotal+=clipped;
        if (hasFloor) {
            // Black through the first 1/256 of usable linear range. A
            // shadow risk flag, not an assertion all detail is unrecoverable.
            var edge=raw.floor_count[c];
            if (!Number.isInteger(edge) || edge<0 || edge+clipped>n) return no;
            bottom+=edge;
            low[c]=edge/n>=0.01;
        }''')
    s=one(s,'    // Freshness and payload validation','''    if (useMass) {
        var sum=0;
        for(var j=0;j<256;j++) {
            var count=raw.raw_mass[j];
            if(!Number.isInteger(count) || count<0 || count>total)return no;
            sum+=count;
        }
        if(sum!==total || (hasFloor && raw.raw_mass[0]!==bottom) ||
           raw.raw_mass[255]<clippedTotal)return no;
    }
    // Freshness and payload validation''')
    s=one(s,'histogram=displayHistogram(raw.histogram);','''histogram=displayHistogram(useMass ? raw.raw_mass : raw.histogram);
        // A non-empty edge must remain visible even against a much taller
        // second peak. Do not stretch a near-white, non-saturated scene.
        if ((useMass ? raw.raw_mass[255]>0 : clippedTotal>0))
            histogram[255]=Math.max(histogram[255],38);
        if (hasFloor && bottom>0) histogram[0]=Math.max(histogram[0],38);''')
    s=one(s,'highValid:raw.highlight_valid === true, lowValid:false','highValid:raw.highlight_valid === true, lowValid:hasFloor')
    return one(s,'high:high, low:[false,false,false]','high:high, low:low')
