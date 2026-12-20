/* G50 only. The last 384 rows use smaller claims. Same one fetch per claim,
 * same join and publication fence. Never borrow references into the next frame. */
#ifndef X2V_G50_ROW_TICKET
#define X2V_G50_ROW_TICKET
#include <stdatomic.h>
struct x2v_row_schedule { _Atomic unsigned ticket; };
static inline void x2v_rows_reset(struct x2v_row_schedule *s) {
    atomic_store_explicit(&s->ticket,0,memory_order_relaxed);
}
static inline int x2v_rows_take(struct x2v_row_schedule *s,unsigned height,
                              unsigned *first,unsigned *last) {
    unsigned n=atomic_fetch_add_explicit(&s->ticket,1,memory_order_relaxed);
    unsigned large=height>384?(height-384)/32:0;
    unsigned start=n<large?32*n:32*large+(n-large)*8;
    if(start>=height)return 0;
    unsigned end=start+(n<large?32:8);
    *first=start; *last=end>height?height:end;
    return 1;
}
#endif
