/* Optional, bounded timing witnesses. No pointers to native buffers.
 * Each slot is reserved only once per process and published with release;
 * an original callback may return after the clip owner has saved or moved on.
 * No new locks, release barriers for the vendor callback, or in-clip I/O. */
#ifndef QG_EVENTS
#define QG_EVENTS 128u
#endif
enum { QG_EXTERNAL, QG_RAW_ORIGINAL, QG_COLOUR_OWN, QG_COLOUR_ORIGINAL, QG_DISK, QG_KINDS };
struct qg_span {
    uint64_t begin, end, cpu;
    uint32_t clip, id, tid, aux;
};
struct qg_cell { struct qg_span v; _Atomic unsigned ready; };
static struct qg_cell qg_cells[QG_KINDS][QG_EVENTS];
static _Atomic unsigned qg_used[QG_KINDS];
static _Atomic uint64_t qg_leave_ns;
static _Atomic unsigned qg_live;
struct qg_local { uint32_t clip, id; };

static inline void qg_note(unsigned kind, struct qg_local local, uint64_t a,
                           uint64_t b, uint64_t cpu, unsigned aux) {
    if (!local.clip || !a || b<=a || kind>=QG_KINDS) return;
    unsigned i=atomic_fetch_add_explicit(&qg_used[kind],1,memory_order_relaxed);
    if (i>=QG_EVENTS) return;
    struct qg_cell *p=&qg_cells[kind][i];
    p->v=(struct qg_span){a,b,cpu,local.clip,local.id,QG_TID(),aux};
    atomic_store_explicit(&p->ready,1,memory_order_release);
}
static inline void qg_arrived(struct qg_local who,uint64_t at,uint64_t begin,int overlap) {
    uint64_t a=atomic_load_explicit(&qg_leave_ns,memory_order_relaxed);
    if (!overlap && a>=begin && at>a && at-a>=25000000u)
        qg_note(QG_EXTERNAL,who,a,at,0,0);
}
static inline void qg_left(uint64_t at) {
    atomic_store_explicit(&qg_leave_ns,at,memory_order_relaxed);
}
static inline void qg_timed(unsigned kind,struct qg_local who,uint64_t a,uint64_t b,
                            uint64_t cpu,unsigned aux) {
    if (who.clip && b>a && b-a>=(kind==QG_DISK ? 30000000u : 8000000u)) {
        int saved=errno;
        uint64_t end=cpu ? g50_cpu() : 0;
        qg_note(kind,who,a,b,cpu && end>=cpu ? end-cpu : 0,aux);
        errno=saved;
    }
}

/* Slow-path file only, outside the clip. First 128 records per category
 * across the process; report any truncation, races or unreturned callbacks. */
static int qg_save(const char *tmp,const char *dest,uint32_t clip,uint64_t begin) {
    FILE *f=fopen(tmp,"w");
    if(!f) return -1;
    unsigned live=atomic_load(&qg_live), pending=0, overflow=0, rows=0;
    int bad=0;
    for(unsigned k=0;k<QG_KINDS;++k) {
        unsigned n=atomic_load_explicit(&qg_used[k],memory_order_relaxed);
        if (n>QG_EVENTS) {overflow+=n-QG_EVENTS;n=QG_EVENTS;}
        for(unsigned j=0;j<n;++j) {
            struct qg_cell *p=&qg_cells[k][j];
            if (!atomic_load_explicit(&p->ready,memory_order_acquire)) {pending++;continue;}
            const struct qg_span *v=&p->v;
            if (v->clip!=clip || v->begin<begin) continue;
            rows++;
            if(fprintf(f,"%u %u %u %u %llu %llu %llu\n",k,v->id,v->tid,v->aux,
                (unsigned long long)v->begin,(unsigned long long)v->end,(unsigned long long)v->cpu)<0)bad=1;
        }
    }
    if(fprintf(f,"QG1 %u %u %llu %u %u %u %u\n",(unsigned)getpid(),clip,
        (unsigned long long)begin,rows,live,pending,overflow)<0)bad=1;
    if(fclose(f) || bad || rename(tmp,dest)){unlinkat(AT_FDCWD,tmp,0);return -1;}
    return 0;
}
