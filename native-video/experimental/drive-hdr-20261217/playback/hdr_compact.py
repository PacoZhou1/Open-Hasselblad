"""Optional motion writer delta, independent of the display lease.

Lossless monochrome P5 gain samples; keep the C9 leaf names for the paired
generation protocol. The base, SDR and static streams remain standard P6.
Apply only to the pinned reclaim source, never to a field binary.
"""
import hashlib
from guard import one

PINS={
    'prr_play.c':'f510b67ea499f6230c102d190214c407832f65aff711cf2f9ee2d19e91373ed9',
    'prr_view.c':'27461905d541d4f2872ccdfc7f0124dc249eee1142b93dbfbf41c4971f8860dd',
}


def build(name, data, *, trial=False):
    if not trial or name not in PINS:
        return data
    if hashlib.sha256(data).hexdigest()!=PINS[name]:
        raise ValueError('Unexpected reclaim input: '+name)
    s=data.decode()
    if name=='prr_play.c':
        s=one(s,'base[M_BYTES],gain[M_BYTES]','base[M_BYTES],gain[M_BYTES/3]')
        s=one(s,'const char header[]="P6\\n486 364\\n255\\n";',
              '''char header[]="P6\\n486 364\\n255\\n";
    if(kind)header[1]='5';''')
        s=one(s,'write_all(fd,pixels,M_BYTES);','write_all(fd,pixels,kind?M_BYTES/3:M_BYTES);')
    else:
        if s.count('v->motion_gain+off;')!=2:
            raise ValueError('motion tile mismatch')
        s=s.replace('v->motion_gain+off;','v->motion_gain+off/3;')
        s=one(s,'map[0]=map[1]=map[2]=gain;', 'map[0]=gain;')
        s=one(s,'gain[3*i]=gain[3*i+1]=gain[3*i+2]=m_gain[key[i]];',
              'gain[i]=m_gain[key[i]];')
        s=one(s,'memset(gain,0,12);','memset(gain,0,4);')
    return s.encode()

