# Read only current flat ProRes RAW. Any other layout falls back to the
# original multi-format indexer; stdout is a private, disposable candidate.
function number(s, key, re,    a, part) {
    if (split(s, a, "\"" key "\":") != 2) return ""
    part = a[2]
    if (!sub(/[,}].*$/, "", part) || part !~ re) return ""
    return part
}
BEGIN {
    printf "{\"schemaVersion\":1,\"clips\":["
    sep = ""
}
FILENAME == ARGV[1] {
    sub(/\*$/, "")
    if (FNR>32768) exit 77
    if ($0 ~ /^X2V_PRR_[0-9_]+[.]json$/) sidecars[$0] = 1
    if ($0 ~ /^X2V_PRR_[0-9_]+[.]ppm$/) thumbs[$0] = 1
    next
}
{
    sub(/\*$/, "")
    # Validate every name. No text from a filename is passed to a shell.
    if (length($0)!=27 || $0 !~ /^X2V_PRR_[0-9]+_[0-9]+[.]mov$/ || substr($0,17,1)!="_") exit 77
    id = substr($0,1,length($0)-4)
    if (!(id ".json" in sidecars) || (prev != "" && prev <= id)) exit 77
    prev = id
    meta = base "/.x2v-meta/" id ".json"
    ok = (getline line < meta)
    if (ok != 1 || length(line)>16384 || line !~ /^\{"schema":1,/ ||
        !index(line, "\"format\":\"ProRes RAW\"") || line !~ /\}$/ ||
        !index(line, "\"width\":3888,\"height\":2912,") ||
        number(line, "error", "^0$") != "0") exit 77
    if ((getline extra < meta)!=0) exit 77
    close(meta)
    duration = number(line,"duration","^(0|[1-9][0-9]*)([.][0-9]+)?$")
    bytes = number(line,"bytes","^[1-9][0-9]*$")
    if (length(duration)==0 || duration+0<=0 || length(bytes)==0) exit 77
    thumb = (id ".ppm" in thumbs) ? base "/.x2v-meta/" id ".ppm" : ""
    printf "%s{\"id\":\"%s\",\"state\":\"saved\",\"finalized\":true,\"source\":\"%s/%s.mov\",\"thumbnail\":\"%s\",\"title\":\"%s\",\"duration\":%s,\"bytes\":%s,\"width\":3888,\"height\":2912,\"format\":\"ProRes RAW\"}", sep,id,base,id,thumb,id,duration,bytes
    sep=","
    count++
}
END { if (count == 0) exit 77; print "]}" }
