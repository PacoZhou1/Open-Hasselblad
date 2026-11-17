#ifndef X2V_WRITER_FAILURE_H
#define X2V_WRITER_FAILURE_H
#include <stdatomic.h>
#include <errno.h>
#include "capture_fault_diag.h"
/* One clip, one terminal writer error. A successful O_DIRECT fallback is not an error. */
static _Atomic int x2v_writer_error;
static _Atomic int x2v_prepare_error;
static _Atomic uint32_t x2v_prepare_stage,x2v_prepare_frame;
static _Atomic uint64_t x2v_prepare_source_us;
static inline void x2v_prepare_note(int error,uint32_t stage,uint32_t frame,uint64_t source_us){
 int zero=0;if(atomic_compare_exchange_strong(&x2v_prepare_error,&zero,error?error:EIO)){
  atomic_store(&x2v_prepare_stage,stage);atomic_store(&x2v_prepare_frame,frame);atomic_store(&x2v_prepare_source_us,source_us);x2v_diag_prepare_ae();
 }
}
static inline void x2v_writer_reset(void){atomic_store_explicit(&x2v_writer_error,0,memory_order_release);atomic_store(&x2v_prepare_error,0);atomic_store(&x2v_prepare_stage,0);atomic_store(&x2v_prepare_frame,0);atomic_store(&x2v_prepare_source_us,0);x2v_diag_reset();}
static inline void x2v_writer_note(int error){int zero=0;atomic_compare_exchange_strong_explicit(&x2v_writer_error,&zero,error?error:EIO,memory_order_acq_rel,memory_order_acquire);}
static inline int x2v_writer_failure(void){return atomic_load_explicit(&x2v_writer_error,memory_order_acquire);}
/* A failed partial keeps its bytes for diagnosis, without adding a success index. */
static inline void x2v_prr_abort_index(struct prr_mov *m){
 if(m->fd>=0)close(m->fd);m->fd=-1;
 free(m->sizes);free(m->offsets);free(m->durations);free(m->keys);
 m->sizes=NULL;m->offsets=NULL;m->durations=NULL;m->keys=NULL;
}
#endif
