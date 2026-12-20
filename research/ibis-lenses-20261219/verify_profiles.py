"""Check named video sessions against original optical tables. Read-only and offline."""
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parents[2]/'local-verification/ibis-lenses-20261219/device'


def coefficients(k):
    name = BASE/(k+'-optical_data_content_c0.json')
    obj = json.loads(name.read_text())['optical_data_constants']
    assert len(obj) == 1, 'expected a prime lens'
    return [round(x*100000) for label in ('focal_length_val','magnification_val','nodal_distance_val')
            for x in obj[0][label]]


def main():
    profiles = {k:coefficients(k) for k in ['28P','55V','90V']}
    assert all(len(row)==9 for row in profiles.values())
    logs = (BASE/'profile.log').read_text().splitlines()
    pattern = re.compile(r'updateLensIbisData\(0, \[fl:\[(.*?)\]\) Success$')
    for suffix in ['.1','']:
        s = (BASE/('excerpt-session.log'+suffix)).read_text()
        pid = re.search(r'owned_service pid=(\d+)',s)[1]
        lines = sorted(row for row in logs if row.startswith('12-19 ') and
                       row.split()[2] == pid and 'camera-service:' in row)
        result = []
        for row in lines:
            match = pattern.search(row)
            if not match:
                continue
            packet = [int(x) for x in re.findall(r'-?\d+',match[1])]
            assert len(packet)==9
            residual = {k:max(abs(x-y) for x,y in zip(packet,ref)) for k,ref in profiles.items()}
            k = min(residual, key=residual.get)
            key = 'cleared' if not any(packet) else (k if residual[k] <= 1 else 'unmatched')
            stamp = row[:18]
            # The three records in the observed session are each in the same millisecond.
            # Missing lines never count as proof of failure or a successful ack.
            nearby = [s for s in lines if s[:18]==stamp]
            result.append(dict(at=stamp,match=key,max_delta_lsb=residual[k] if any(packet) else None,
                               complete=any('All lens data segments set!' in s for s in nearby),
                               confirmed=any('::Pending -> IbisControl::LensDataState::Set' in s for s in nearby)))
        publications = [s for s in lines if 'publishIbisLensParameters(' in s]
        print(json.dumps(dict(pid=pid, packets=result or 'not captured',
                              publishes_ok=sum(s.endswith(' Success') for s in publications),
                              unsuccessful=sum('Failed' in s for s in publications),
                              first=publications[0][:18] if publications else None,
                              last=publications[-1][:18] if publications else None)))


if __name__ == '__main__':
    main()
