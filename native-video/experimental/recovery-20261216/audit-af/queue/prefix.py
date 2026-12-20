"""Optional first-batch experiment; independent of the observation patch."""
from probe import one


def change(s):
    return one(s,'        int e = ring_write(fd, from, to), err = e ? errno : 0;',
               '''        /* The ordinary MOV descriptor already owns the first 36 bytes.
         * Keep that entire aligned prefix on it; begin direct writes at 4 KiB.
         * Retire no bytes until the whole original batch succeeds. Existing
         * direct-write fallback retries the entire original interval. */
        const uint64_t prefix=direct && !from && to>=DIO_ALIGN ? DIO_ALIGN : 0;
        int e=prefix ? ring_write(ofd,0,prefix) : 0;
        if(!e)e=ring_write(fd,from+prefix,to);
        int err=e ? errno : 0;''')
