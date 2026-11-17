#ifndef X2V_CAPTURE_FAULT_DIAG_H
#define X2V_CAPTURE_FAULT_DIAG_H
#include <stdint.h>
#include <stdatomic.h>
#ifndef X2V_CAPTURE_FAULT_DIAGNOSTICS
#define X2V_CAPTURE_FAULT_DIAGNOSTICS 0
#endif
extern int x2v_prr_cached_ae(uint32_t out[3]) __attribute__((weak));
static _Atomic uint64_t x2v_raw_previous_word,x2v_raw_before_us,x2v_raw_after_us;
static _Atomic uint32_t x2v_raw_before_id,x2v_raw_after_id;
static _Atomic int x2v_raw_gap_seen,x2v_prepare_ae_valid;
static uint32_t x2v_prepare_ae[3];
static inline void x2v_diag_reset(void){
 atomic_store(&x2v_raw_previous_word,0);atomic_store(&x2v_raw_gap_seen,0);
 atomic_store(&x2v_raw_before_us,0);atomic_store(&x2v_raw_after_us,0);
 atomic_store(&x2v_raw_before_id,0);atomic_store(&x2v_raw_after_id,0);
 atomic_store(&x2v_prepare_ae_valid,0);x2v_prepare_ae[0]=x2v_prepare_ae[1]=x2v_prepare_ae[2]=0;
}
static inline void x2v_diag_prepare_ae(void){
#if X2V_CAPTURE_FAULT_DIAGNOSTICS
 uint32_t words[3];if(x2v_prr_cached_ae&&!x2v_prr_cached_ae(words)){
  for(unsigned i=0;i<3;i++)x2v_prepare_ae[i]=words[i];atomic_store(&x2v_prepare_ae_valid,1);
 }
#endif
}
static inline void x2v_diag_raw(uint32_t sequence,uint64_t source_us,unsigned fps){
#if X2V_CAPTURE_FAULT_DIAGNOSTICS
 uint64_t word=((uint64_t)sequence<<32)|(uint32_t)source_us;
 uint64_t prev=atomic_exchange_explicit(&x2v_raw_previous_word,word,memory_order_relaxed);
 if(!prev||!fps)return;
 uint32_t before=(uint32_t)(prev>>32),delta_us=(uint32_t)source_us-(uint32_t)prev;
 /* One atomic tuple preserves ID/time pairing even with concurrent callers.
  * Modular us delta reconstructs the previous full timestamp across 2^32 us. */
 int32_t signed_delta=(int32_t)delta_us;
 if(sequence-before!=1u||signed_delta<=0||(uint32_t)signed_delta>1500000u/fps){
  int zero=0;if(atomic_compare_exchange_strong(&x2v_raw_gap_seen,&zero,1)){
   atomic_store(&x2v_raw_before_id,before);atomic_store(&x2v_raw_after_id,sequence);
   atomic_store(&x2v_raw_before_us,(uint64_t)((int64_t)source_us-signed_delta));atomic_store(&x2v_raw_after_us,source_us);
  }
 }
#else
 (void)sequence;(void)source_us;(void)fps;
#endif
}
#endif
