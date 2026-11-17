#ifndef X2V_DYNAMIC_ROWS_H
#define X2V_DYNAMIC_ROWS_H
#include <stdatomic.h>
#define X2V_ROW_CHUNK 32u
struct x2v_row_schedule { _Atomic unsigned next_row; };
static inline void x2v_rows_reset(struct x2v_row_schedule *s)
{
    atomic_store_explicit(&s->next_row,0,memory_order_relaxed);
}
/* Dispatch mutex publishes the reset. Relaxed fetch_add only assigns disjoint
 * row ranges; the existing pool join is still mandatory before source unmap.
 */
static inline int x2v_rows_take(struct x2v_row_schedule *s,unsigned height,
    unsigned *first,unsigned *last)
{
    unsigned f=atomic_fetch_add_explicit(&s->next_row,X2V_ROW_CHUNK,memory_order_relaxed);
    if(f>=height)return 0;
    *first=f;*last=height-f<X2V_ROW_CHUNK?height:f+X2V_ROW_CHUNK;
    return 1;
}
#endif
