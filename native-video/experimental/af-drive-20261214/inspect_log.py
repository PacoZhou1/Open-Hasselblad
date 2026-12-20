"""Offline: supply only fresh lines since a stock drive change/owned service launch."""
import json,re,sys
from pathlib import Path

LINE=re.compile(r'^\d\d-\d\d \d\d:\d\d:\d\d\.\d+\s+(\d+)\s+\d+\s+[A-Z]\s+camera-service:\s+(.*)$')
def inspect(lines,pid,*,bounded=False):
    # Never use a DBus command echo, another service PID or an old false.
    drive=allow=ack=None
    records=[]
    for n,line in enumerate(lines,1):
        r=LINE.match(line)
        if not r or int(r[1])!=pid:continue
        msg=r[2]
        set_mode=re.search(r'MetadataControl::setDriveMode\(.*?\): HblmTypes::E_DriveModes_(\w+)\s*$',msg)
        signal=re.search(r'X2DCameraStateMachine::updateFastCaptureAllowedWithNoti\(.*?\): Fast capture allowed: (true|false)\s*$',msg)
        receipt=re.search(r'MessageNotification::setResult\(.*?\): MessageNotification\[[^]]+\] updateFastCaptureAllowed( with exMCU ack)? (\w+)\s*$',msg)
        if set_mode:
            # Only in an isolated transaction (before request to readback,
            # excluding restoration) can the FSM log precede the metadata log.
            paired=(bounded and drive is None and allow is False and ack is None
                    and records==[[n-1,'allow',False]] and set_mode[1]=='SlowBurst'
                    and 0 <= _ms(line)-_ms(lines[n-2]) <= 25)
            drive=set_mode[1]
            if not paired:allow=ack=None
            records.append([n,'set',drive])
        if signal:
            allow=signal[1]=='true'
            ack=None
            records.append([n,'allow',allow])
        if receipt and allow is not None:
            ack=receipt[2]=='Success' and ack is not False
            records.append([n,'controller' if receipt[1] else 'service',receipt[2]])
    clean=not bounded or (sum(x[1]=='set' for x in records)==1 and
                           not any(x[1]=='allow' and x[2] for x in records))
    return dict(pid=pid,drive=drive,allowed=allow,success=ack,
                evidence=(clean and drive=='SlowBurst' and allow is False and ack is True),trace=records[-8:])

def _ms(line):
    h,m,s,ms=map(int,re.split('[:.]',line[6:18]))
    return ((h*60+m)*60+s)*1000+ms

if __name__=='__main__':
    report=inspect(Path(sys.argv[1]).read_text(errors='replace').splitlines(),int(sys.argv[2]))
    print(json.dumps(report))
    sys.exit(0 if report['evidence'] else 1)
