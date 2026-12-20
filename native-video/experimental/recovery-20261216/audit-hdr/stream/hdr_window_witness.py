"""Optional probe source diagnostics for a new checkout; B6 stays pinned."""
from pathlib import Path
import hashlib
HERE=Path(__file__).resolve().parent
PIN='8fd1aab9e068cf65f145ed615c9ab9423adc90ad98b3321d9f6f6f92fd3cda66'


def frame(blob):
    assert hashlib.sha256(blob).hexdigest()==PIN
    body=blob.decode()
    assert body.endswith('}\n')
    return (body[:-2]+(HERE/'Signals.inc').read_text()+'\n}\n').encode()
