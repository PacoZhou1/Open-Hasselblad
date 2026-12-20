# Reads only validated clip IDs. ARGV 1 = metadata names, 2 = checked legacy
# media, 3 = top-level names. Shell commands never receive text from AWK.
function stopbad() { failed=1; exit 75 }
function number(s,key,pattern, a,t) {
    if (split(s,a,"\"" key "\"[[:space:]]*:[[:space:]]*") != 2) return ""
    t=a[2]
    if (!sub(/[,}].*$/,"",t)) return ""
    sub(/[[:space:]]+$/,"",t)
    return t ~ pattern ? t : ""
}
function entry(id,flat, meta,media,th,w,h,fmt,line,tail,err,duration,bytes,k) {
    if (flat) {
        meta=base "/.x2v-meta/" id ".json"
        media=base "/" id ".mov"
        th=(id in thumbs) ? base "/.x2v-meta/" id ".ppm" : ""
    } else {
        meta=base "/" id "/clip.json"
        media=base "/" id "/" legacy[id]
        th=legacy_thumb[id] ? base "/" id "/thumb.ppm" : ""
    }
    if ((getline line < meta)!=1 || length(line)>65536 ||
        (getline tail < meta)!=0) stopbad()
    close(meta)
    if (line !~ /^[[:space:]]*\{.*\}[[:space:]]*$/) stopbad()
    err=number(line,"error","^-?(0|[1-9][0-9]*)$")
    if (length(err)==0) stopbad()
    if (err+0!=0) return 0
    duration=number(line,"duration","^(0|[1-9][0-9]*)([.][0-9]+)?$")
    bytes=number(line,"bytes","^(0|[1-9][0-9]*)$")
    if (!length(duration) || !length(bytes) || length(duration)>32 || length(bytes)>20) stopbad()
    if (duration+0<=0 || bytes+0<=0) return 0
    w=3888; h=2912; fmt="ProRes RAW"
    if (id ~ /^X2V_H264_/) { w=1300; h=970; fmt="H.264" }
    else if (id ~ /^X2V_DNG_/) fmt="CinemaDNG"
    # Preserve original numeric tokens, including fractional zeros and >4 GiB.
    records[id]=sprintf("{\"id\":\"%s\",\"state\":\"saved\",\"finalized\":true,\"source\":\"%s\",\"thumbnail\":\"%s\",\"title\":\"%s\",\"duration\":%s,\"bytes\":%s,\"width\":%d,\"height\":%d,\"format\":\"%s\"}",id,media,th,id,duration,bytes,w,h,fmt)
    k=id; sub(/^X2V_[A-Z0-9]+_/,"",k)
    order[id]="t" k " " id
    ids[++n]=id
    return 1
}
function merge_sort( step,lo,mid,hi,i,j,k) {
    for (step=1;step<n;step*=2) {
        for (lo=1;lo<=n;lo+=2*step) {
            mid=lo+step; hi=lo+step*2
            if (hi>n+1) hi=n+1
            i=lo; j=mid
            for (k=lo;k<hi;k++) {
                if (j>=hi || (i<mid && order[ids[i]]>order[ids[j]])) tmp[k]=ids[i++]
                else tmp[k]=ids[j++]
            }
        }
        for(i=1;i<=n;i++)ids[i]=tmp[i]
    }
}
FNR>65536 { stopbad() }
FILENAME==ARGV[1] {
    sub(/\*$/,"")
    if (/^X2V_PRR_[A-Za-z0-9_-]+[.]json$/) { sub(/[.]json$/,"");sidecars[$0]=1 }
    else if (/^X2V_PRR_[A-Za-z0-9_-]+[.]ppm$/) { sub(/[.]ppm$/,"");thumbs[$0]=1 }
    next
}
FILENAME==ARGV[2] {
    if (NF!=3 || $1 !~ /^X2V_(PRR|H264|DNG)_[A-Za-z0-9_-]+$/ ||
        $2 !~ /^(clip[.]mov|clip[.]mp4|proxy[.]mp4)$/ || $3 !~ /^[01]$/) stopbad()
    legacy[$1]=$2;legacy_thumb[$1]=$3; all[$1]=1
    next
}
{
    sub(/\*$/,"")
    if (/^X2V_PRR_[A-Za-z0-9_-]+[.]mov$/) {
        sub(/[.]mov$/,"")
        if ($0 in sidecars) {files[$0]=1;all[$0]=1}
    }
}
END {
    if (failed) exit 75
    for (id in all) {
        if ((id in files) && entry(id,1)) continue
        if (id in legacy) entry(id,0)
    }
    if (!n && prior!="") {
        ok=(getline old < prior); close(prior)
        if (ok!=1) exit 75
        if (old!="{\"schemaVersion\":1,\"clips\":[]}") exit 76
    }
    merge_sort()
    printf "{\"schemaVersion\":1,\"clips\":["
    for(i=1;i<=n;i++)printf "%s%s", (i>1?",":""), records[ids[i]]
    print "]}"
}
