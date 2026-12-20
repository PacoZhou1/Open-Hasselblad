"""Host binding for a single exposure group in one pinned local DCF directory.
No capture, file removals, persistent state or symlink inputs. A folder diff
does not establish a sensor displacement: always follow with optical checks."""
import os,re,stat,contextlib
from dataclasses import dataclass
from pathlib import Path
import merge as m

@dataclass(frozen=True)
class Listing:
    root: Path
    directory: tuple
    files: tuple
def scan(directory):
    p=Path(directory).absolute()
    def key():
        d=p.lstat()
        m.reject(stat.S_ISDIR(d.st_mode),'need real folder')
        return d.st_dev,d.st_ino,d.st_mtime_ns,d.st_ctime_ns
    version=key()
    files=[]
    for f in p.iterdir():
        if f.suffix.upper() not in ('.3FR','.JPG','.HIF','.HEIF','.DNG','.JPEG'):continue
        s=f.lstat()
        m.reject(stat.S_ISREG(s.st_mode) and s.st_dev==version[0],'unexpected media identity')
        files.append((f.name,(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)))
    m.reject(version==key(),'directory changed during scan')
    return Listing(p,version[:2],tuple(sorted(files)))
def fresh(before,settled,confirmed):
    m.reject(settled==confirmed and before.root==settled.root and
             before.directory==settled.directory,'unsettled or changed media')
    old,now=map(lambda s:dict(s.files),(before,settled))
    m.reject(old.items()<=now.items(),'existing images changed')
    files=sorted(now.keys()-old.keys())
    m.reject(len(files)==6 and all(re.fullmatch(r'B[0-9]{7}\.3FR',p) for p in files),
             'need exactly six new camera RAWs')
    first=int(files[0][1:8])
    m.reject(files==[f'B{first+k:07}.3FR' for k in range(6)],'numbering gap')
    m.reject(len({now[f][:2] for f in files})==6 and all(now[f][2]>=210510344 for f in files),
             'missing data or duplicate input')
    return [before.root/f for f in files]
def assemble(before,settled,output):
    """Run after a separate recorder reports capture done, idle and restored."""
    m.reject(output.absolute().parent.resolve()!=before.root.resolve(),'keep the test output out of DCIM')
    paths=fresh(before,settled,scan(before.root))
    with contextlib.ExitStack() as stack:
        expected=dict(settled.files)
        fs=[]
        for f in paths:
            handle=stack.enter_context(m.reader(f))
            m.reject(m.fingerprint(handle)==expected[f.name],'group changed before merge')
            fs.append(handle)
        return m.from_open(fs,output,lambda:scan(before.root)==settled)
