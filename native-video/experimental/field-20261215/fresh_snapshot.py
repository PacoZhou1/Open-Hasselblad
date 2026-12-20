"""Bounded observation, not an action loop. All reads and posting are passed in.
Host wall time and camera boottime are never compared to each other."""
import re,time,secrets
def observe(identify,read_ui,post,timeout=4.0,monotonic=time.monotonic,pause=time.sleep):
    start=monotonic()
    initial=identify()
    alive=initial['uptime']
    assert type(alive)==int and alive>=0 and initial['fresh'] is True
    tag='diagsnapshot'+str(secrets.randbits(57))
    post(tag)
    while monotonic()-start<timeout:
        pause(.13)
        try:item=read_ui()
        except (ValueError,EOFError):continue
        if not isinstance(item,dict) or item.get('observation')!=tag:continue
        current=identify()
        if monotonic()-start>=timeout:break
        if (initial['boot_id'],initial['supervisor_pid'],initial['gui_pid'])!=(current['boot_id'],current['supervisor_pid'],current['gui_pid']):
            raise RuntimeError('Owner changed during observation')
        if current['fresh'] is not True or type(item.get('up'))!=int or not alive<=item['up']<=current['uptime']:continue
        if current['uptime']-item['up']>1 or not 0<=item.get('seenAgeMs',-1)<2000:continue
        if item.get('transition') is not False or item.get('ownerMode')!=current['mode']:continue
        if current.get('job_kind') or current.get('boot_pending'):continue
        return item
    raise TimeoutError('No new GUI acknowledgement')

def telemetry(main):
    from ui_stage import one
    s=one(main,'    function writeTelemetry(force) {','''    property string currentObservation: ""
    function writeTelemetry(force) {''')
    s=one(s,'if (/^diagsnapshot[0-9]+$/.test(cmd)) root.writeTelemetry(true);','''if (/^diagsnapshot[0-9]+$/.test(cmd)) {
                    root.currentObservation=cmd
                    root.writeTelemetry(true)
                }''')
    s=one(s,'var s = {diagnosticsActive:','''var s = {observation:root.currentObservation,ownerMode:rec.mode,transition:modeTransition.active,
                 currentUsbQuestion:root.isUsbQuestion,autoPhocus:root.autoPhocus,usbDecision:root.usbLastReason,
                 sixAvailable:root.sixAvailable,sixReady:root.sixAllowed,sixStep:root.sixStep,sixWaiting:root.sixWaiting,
                 diagnosticsActive:''')
    return s

if __name__=='__main__':
    import json
    from ui_stage import WORK
    stale=json.loads((WORK/'z8/usb-dialog.json').read_text())
    receipt=json.loads((WORK/'z8/usb-last.json').read_text())
    stamp=receipt['state']['uptime']
    assert stamp-stale['up']>200
    def scenario(flag):
        clock=[0.]
        ticket=[]
        def identity():
            data=dict(receipt['state'],boot_id='a',gui_pid=933)
            if clock[0]>.3:
                if flag=='boot':data['boot_id']='b'
                if flag=='gui':data['gui_pid']=934
                if flag=='supervisor':data['supervisor_pid']+=1
                if flag=='job':data['job_kind']='enter'
            return data
        def read():
            if flag=='old' or clock[0]<.3:return stale
            value=dict(observation=ticket[0],up=stamp,ownerMode='photo',seenAgeMs=32,transition=False)
            if flag=='stale_up':value['up']=stamp-1
            if flag=='late':value['seenAgeMs']=2000
            if flag=='switching':value['transition']=True
            if flag=='mode':value['ownerMode']='video'
            if flag=='other':value['observation']='diagsnapshot41'
            if flag=='busy':raise ValueError()
            return value
        try:
            item=observe(identity,read,ticket.append,timeout=1,monotonic=lambda:clock[0],pause=lambda dt:clock.__setitem__(0,clock[0]+dt))
            assert item['observation']==ticket[0] and flag=='fresh'
        except RuntimeError:
            assert flag in ('boot','supervisor','gui')
        except TimeoutError:
            assert flag not in ('boot','supervisor','gui','fresh')
        assert len(ticket)==1
    cases='fresh old other switching mode stale_up late busy job boot gui supervisor'.split()
    for case in cases:scenario(case)
    print('PASS',len(cases),'cases; stale by',stamp-stale['up'],'s')
