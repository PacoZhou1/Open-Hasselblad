/* Exercise the receiver's actual reservation and export routines. */
#include <assert.h>
#include "frame_evidence.h"
static struct x2v_frame_evidence ev;
static void mock(unsigned n) {
    x2v_fe_reset(&ev);
    for(unsigned i=0;i<n;i++){
        struct x2v_fe_record *r=x2v_fe_begin(&ev,500+i,4195000000ULL+i*20000ULL,1000000+i,1,0);
        assert((r!=NULL)==(i<4096));
        x2v_fe_prepare(r,1,100001,0);
        x2v_fe_outcome(r,X2V_FE_QUEUED);
        x2v_fe_end(r,2000000+i);
    }
}
int main(void) {
    mock(4096);
    assert(!x2v_tail_finish("empty",4096,2,5,17,18,19));
    assert(access("empty",F_OK));
    mock(92161);
    assert(x2v_tail_finish("large",92161,2,5,17,18,19)==-2);
    assert(access("large",F_OK));
    mock(92160);
    assert(x2v_tail_finish("no-parent/fail",92160,2,5,17,18,19)==-1);
    assert(x2v_tail_finish("limit",92160,2,5,17,18,19)==1);
    mock(90000);
    assert(atomic_load(&ev.overflow)==90000-4096);
    assert(x2v_tail_finish("g50-ids.bin",atomic_load(&ev.reserved),2,5,17,18,19)==1);
    assert(!x2v_fe_save(&ev,"frames.jsonl",2,5,50,17,18,19));
    return 0;
}
