"""Create a durable, *offline* comparison unit for the existing 50p controller.
Nothing in this module writes to a device or changes the default frame rate."""
from pathlib import Path
import hashlib,json,sys,tempfile,shutil
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/next-20261215/g50'
SRC=HERE.parent/'full50-20261214'
sys.path.insert(0,str(SRC))
import pair
def prepare():
    OUT.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        tmp=Path(td)
        t=pair.prepare()
        stats=pair.build(tmp,t)
        prior=json.loads((SRC/'pair-results.json').read_text())
        for key in ('source','parent','abi_match'):
            if prior['compile'][key]!=stats[key]:raise RuntimeError('source or parent changed: '+key)
        for sanitizer in ('address,undefined','thread'):
            results=pair.test(tmp,t,sanitizer)
            if results!=prior[sanitizer]:raise RuntimeError(results)
            stats[sanitizer]=results
        binary=tmp/'pair50.so'
        if stats['build']!=hashlib.sha256(binary.read_bytes()).hexdigest():raise RuntimeError('wrong build')
        stats['reproduced_bytes']=stats['build']==prior['compile']['build']
        stats.update(offline=True,installed=False,geometry=[3888,2912],source_rate=50,monitor_rate=25,
            scope='Only the encoder slot wait changes. No change to the producer, preprocessing or camera settings.')
        for item in ('pair50.so','prr_enc.c'):
            (tmp/item).replace(OUT/item)
        (OUT/'receipt.json').write_text(json.dumps(stats,indent=2)+'\n')
        print(stats)
if __name__=='__main__':prepare()
