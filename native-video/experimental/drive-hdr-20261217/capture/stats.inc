/* Compact per-MOV receipt. All writer/harvest counters are changed only
 * under S.mu while the clip is open. No logging or file I/O on a frame. */
static struct {
    uint64_t block_ns, block_at_ns;
    uint64_t write_ns, write_at_ns, write_offset;
    uint32_t blocks, write_bytes;
} pressure;
static _Atomic unsigned first_miss, last_miss;
static void pressure_reset(void) {
    memset(&pressure,0,sizeof pressure);
    atomic_store(&first_miss,0);
    atomic_store(&last_miss,0);
}
/* Ordinals are one-based at the raw callback. An upstream gap is tracked
 * separately via native IDs; these are not presentation timestamps. */
static void missed_callback(unsigned ordinal) {
    unsigned a=atomic_load(&first_miss);
    while((!a || ordinal<a) && !atomic_compare_exchange_weak(&first_miss,&a,ordinal)){}
    unsigned b=atomic_load(&last_miss);
    while(ordinal>b && !atomic_compare_exchange_weak(&last_miss,&b,ordinal)){}
}
static void pressure_block(uint64_t started,uint64_t ended) {
    if(!started||ended<started)return;
    ++pressure.blocks;
    if(ended-started>pressure.block_ns){
        pressure.block_ns=ended-started;
        pressure.block_at_ns=started;
    }
}
static void pressure_write(uint64_t started,uint64_t ended,uint64_t from,uint64_t to) {
    if(ended<started||ended-started<=pressure.write_ns)return;
    pressure.write_ns=ended-started;
    pressure.write_at_ns=started;
    pressure.write_offset=from;
    pressure.write_bytes=(uint32_t)(to-from);
}
static unsigned offset_ms(uint64_t started,uint64_t t){
    return t>started?(unsigned)((t-started)/1000000):0;
}
