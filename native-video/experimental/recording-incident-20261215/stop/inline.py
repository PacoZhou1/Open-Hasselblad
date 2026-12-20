"""Unpublished test: remove external printf calls within the PRR job only.
Sequence, atomic command rename, receipt identity and all route checks stay unchanged.
"""
from pathlib import Path
import json,tarfile,hashlib,sys,subprocess
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
Y=ROOT/'local-verification/recording-incident-20261215/y/release'
def supervisor():
    m=json.loads((Y/'manifest.json').read_text())
    with tarfile.open(Y/m['package']) as a:
        orig=a.extractfile('payload'+m['supervisor']).read()
    assert hashlib.sha256(orig).hexdigest()==m['files'][m['supervisor']]
    return orig.decode()
def edit(s):
    assert 'report_line(){ print -r -- "$1"; }' in s
    start=s.index('\nsend_record() {')
    end=s.index('\nstart_job() {',start)
    body=s[start:end]
    for args in ('"$s"', '"$s" rec "$d" "$codec"', '"$CMD_ID" "$START_SOURCE" "$s" "$d" "$START_TICK" "${up%%.*}"',
                 '"$n"', '"$n" stop', '"$d"'):
        parts=args.split()
        template=' '.join('%s' if p.startswith('"') else p for p in parts)
        fields=' '.join(p for p in parts if p.startswith('"'))
        old="printf '"+template+"\\n' "+fields
        assert body.count(old)==1,old
        body=body.replace(old,'report_line "'+args.replace('"','')+'"')
    assert 'printf ' not in body and body.count('mv "$LIVE/command.tmp" "$LIVE/command"')==2
    updated=s[:start]+body+s[end:]
    subprocess.run(['sh','-n'],input=updated,text=True,check=True)
    return updated
