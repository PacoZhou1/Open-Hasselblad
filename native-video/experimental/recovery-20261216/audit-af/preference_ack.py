"""Offline transform only. Repair the lost-receipt branch in the A9 daemon."""
from fence import one


def daemon(source):
    source=one(source,'owner=$1;last=\n','owner=$1;last=;published=\n')
    line=r'''        printf '%s\n' "$seq" > "$LIVE/vot-pref-ack.tmp" && mv "$LIVE/vot-pref-ack.tmp" "$LIVE/vot-pref-ack"'''
    source=one(source,line+'\n        last=$seq','        last=$seq')
    return one(source,'        idle_wait "$last"',r'''        # A failed receipt is not a failed commit. Recheck owner, generation,
        # session and the current request on each normal loop before retrying.
        if [ "$published" != "$last" ]; then
            if printf '%s\n' "$seq" > "$LIVE/vot-pref-ack.tmp" &&
                    mv "$LIVE/vot-pref-ack.tmp" "$LIVE/vot-pref-ack"; then
                published=$last
            else
                sleep .1
                continue
            fi
        fi
        idle_wait "$last"''')
