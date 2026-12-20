"""Offline reader for one short saved display log from one boot.

Usage: python3 -B lifecycle.py <saved.log> [--first N --last M]
Output is allow-listed evidence, not a panel verdict. No device/API calls.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

HEADER = re.compile(
    r'(?P<t>\d\d-\d\d \d\d:\d\d:\d\d[.]\d+)\s+(?P<pid>\d+)\s+\d+\s+\w\s+'
    r'(?P<app>camera-gui|weston|camera-system)\s*:\s*(?P<body>.*)')
PATTERNS = {
    'buffer': r'setBufferDisplayMode:\s*Client:\s*(0x[\da-fA-F]+),\s*switch buffer mode to:\s*(\d+)',
    'panel_lut': r'Lut received:\s*WaylandMonitor::LutUsage::(\w+)\s+(\d+)\s+(\d+)\s+(\d+)',
    'lut_invalidated': r'eagleLutInvalidated\(',
    'lut_error': r'Failed to (?:find LUT for|request lut)|failed to load lut',
    'buffer_pending': r'Buffer config still not ready',
    'buffer_setup': r'Setting up buffer config on render thread',
    'buffer_missing': r'wont do buffer config',
    'brightness_conflict': r'Brightness inconsistency|Inconsistent brightness mode',
    'display_scene': r'User Scene:\s*(\d+),\s*Display mode:\s*(\d+)',
    'title': r'shell_surface_set_title:\s*(playback|ftgVideo|gui|display engine\(liveview\))\s',
    'layer': r'shell_surface_update_layer:\s*"(playback|ftgVideo|gui|display engine\(liveview\))" is visible:\s*(\d+x\d+)',
    'layer_staging': r'shell_surface_update_layer:\s*"(playback|ftgVideo|gui)" has incorrect size',
    'browse': r'browse view state:\s*(\w+)',
    'grid': r'grid visible\s+(true|false)',
    'list': r'list visible\s+(true|false)',
    'photo_window': r'HDR window visible:\s*(true|false)',
    'guide_window': r'FTG video window visible:\s*(true|false)',
    'content': r'(Fullsize|Flickable)\s+(HDR|SDR)\s+(?:preview|image) visible:\s*(true|false)',
    'histogram_debug': r'loadHdr\s+(true|false)\s+isHdr\s+(true|false)\s+disableHdr\s+(true|false)',
}
RULES = [(name,re.compile(pattern)) for name,pattern in PATTERNS.items()]


def analyze(log,first=1,last=None):
    aliases = {}
    ordered = []
    pending = {}
    cycles = []
    counts = Counter()
    for n,line in enumerate(log,1):
        if n<first: continue
        if last and n>last: break
        if 'camera-gui' not in line and 'weston' not in line and 'camera-system' not in line: continue
        header = HEADER.search(line)
        if not header: continue
        app,pid = header['app'],int(header['pid'])
        for name,rule in RULES:
            m = rule.search(header['body'])
            if not m: continue
            row = dict(line=n,t=header['t'],pid=pid,source=app,event=name)
            if name=='buffer':
                if app!='weston': continue
                key = (pid,m[1].lower())
                alias = aliases.setdefault(key,len(aliases)+1)
                mode = int(m[2])
                row.update(client=alias,requested=mode)
                if mode==2:
                    pending.setdefault(alias,n)
                elif mode==1 and alias in pending:
                    cycles.append(dict(client=alias,on_line=pending.pop(alias),off_line=n))
                elif mode not in (1,2):
                    pending.pop(alias,None)
            elif name=='panel_lut':
                if app!='camera-gui': continue
                row.update(usage=m[1],headroom_ev=int(m[2])/10000,
                           other_fields=[int(m[3]),int(m[4])])
            elif m.groups():
                row['fields'] = list(m.groups())
            counts[name]+=1
            ordered.append(row)
            break
    return dict(scope="Saved log only. Match one client in one uninterrupted run; no proof of panel HDR, surface depth or luminance.",
                lines=[first,last],counts=dict(counts),buffer_request_cycles=cycles,
                no_observed_mode1_after_mode2=[dict(client=k,on_line=v) for k,v in pending.items()],
                events=ordered)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('log',type=Path)
    ap.add_argument('--first',type=int,default=1)
    ap.add_argument('--last',type=int)
    a = ap.parse_args()
    if a.first<1 or (a.last is not None and a.last<a.first): ap.error('invalid line selection')
    if a.log.is_symlink() or not a.log.is_file(): ap.error('expected a regular saved local log')
    with a.log.open('r',errors='replace') as f:
        print(json.dumps(analyze(f,a.first,a.last),indent=2))
