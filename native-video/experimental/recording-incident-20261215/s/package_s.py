"""Build from pristine Q, not from a staged R. All system objects except the loader are Q's."""
from delta import *
import build as r
import tempfile
def main():
    r.parts=parts
    r.V='20261215s'
    r.G=r.G.replace('20261215r',r.V)
    r.R=r.R.replace('20261215r',r.V)
    r.D=r.D/'s'
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        for name in ('rates.sh','revert.sh'):
            (p/name).write_text((r.N/name).read_text().replace('20261215r',r.V))
        r.N=p
        r.main()
if __name__=='__main__':main()
