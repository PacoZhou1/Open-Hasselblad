"""Small source-level overlay; PRR preprocessor/encoder/ISP/VOT remain byte-for-byte source."""
from derive import once


def attach(s,rate,step):
    if rate not in (24,25,30) or (step!=12 and (rate,step)!=(24,2)):
        raise ValueError('unsupported rate or step')
    old=s
    s=once(s,'enum { COPY_WHOLE, COPY_PACK12, COPY_VIEW };',f'''#define MON_STEP {step}
#define MON_RATE "{rate}"
struct lw_cell;
static void mon_start(void),mon_quiet(void),mon_stop(void),mon_resume(void);
static struct lw_cell *mon_take(const void *,const uint16_t *,size_t,uint64_t);
static void mon_finish(struct lw_cell *,int,uint64_t);
static int mon_available(void);
enum {{ COPY_WHOLE, COPY_PACK12, COPY_VIEW, COPY_MONITOR }};''')
    s=once(s,'    if (!e) tools_stats_maybe(p, u64(frame, 0x30));',
           '''    if (!e && how!=COPY_MONITOR) tools_stats_maybe(p, u64(frame, 0x30));''')
    s=once(s,'    void *handle = (void *)(uintptr_t)u64(frame, 0x20), *p = NULL;\n    uint32_t size = 0;\n    if (!handle) return EINVAL;',
           '''    uint64_t entered=(how==COPY_VIEW || how==COPY_MONITOR) && mon_available()? now_ns()/1000:0;
    if(how==COPY_MONITOR && !entered)return EAGAIN;
    void *handle = (void *)(uintptr_t)u64(frame, 0x20), *p = NULL;
    uint32_t size = 0;
    if (!handle) { if(entered)mon_finish(NULL,0,entered);return EINVAL; }''')
    s=once(s,'''    if (e) return e;
    if ((e = duss_hal_mem_map(handle, &p))) return e;
    e = p ? duss_hal_mem_sync_ext(handle, 1, 0, bytes) : EFAULT;''',
           '''    if (e) { if(entered)mon_finish(NULL,0,entered);return e; }
    if ((e = duss_hal_mem_map(handle, &p))) {
        if(entered)mon_finish(NULL,0,entered);
        return e;
    }
    e = p ? duss_hal_mem_sync_ext(handle, 1, 0, bytes) : EFAULT;''')
    s=once(s,'''    else if (!e) memcpy(dst, p, bytes);
    int u = duss_hal_mem_unmap(handle);''','''    else if (!e && how!=COPY_MONITOR) memcpy(dst, p, bytes);
    struct lw_cell *monitor=!e && entered?mon_take(frame,p,bytes,entered):NULL;
    int u = duss_hal_mem_unmap(handle);
    if(entered)mon_finish(monitor,!e && !u,entered);''')
    if step==2:
        anchor='    for (int i = 0; ok && !skip && S.pvr_rows[1] && i < 2; i++) {'
        s=once(s,anchor,'''    // Never run the ISP thumbnail or histogram on an additional monitor read.
    if (ok && skip && !(n%MON_STEP) && !overlap && !atomic_load(&S.recording) && mon_available()) {
        int saved=errno;
        (void)map_copy(frame,NULL,X2V_BYTES,COPY_MONITOR);
        errno=saved;
    }
'''+anchor)
    s=once(s,'                if (!strcmp(verb, "rec") && (st == ST_IDLE || st == ST_ERROR)) {',
        '''                if (!strcmp(verb, "rec") && (st == ST_IDLE || st == ST_ERROR)) {
                    mon_quiet();''')
    s=once(s,'    S.last_seconds = secs;','    S.last_seconds = secs;\n    mon_resume();')
    for verb in ('quit','release'):
        anchor='                } else if (!strcmp(verb, "'+verb+'")) {'
        s=once(s,anchor,anchor+'\n                    mon_stop();')
    anchor='    if (!e) e = pthread_create(&th, NULL, control_thread, NULL);'
    s=once(s,anchor,'    if (!e) mon_start();\n'+anchor)
    s+='\n#include "device.inc"\n'
    def hot(v):
        i=v.index('    if (atomic_load(&S.recording)) {',v.index('static void on_raw('))
        return v[i:v.index("    /* After the clip",i)]
    assert hot(old)==hot(s)
    return s
