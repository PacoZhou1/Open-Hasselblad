#ifndef X2V_FUSED_NR_H
#define X2V_FUSED_NR_H
#include "nr_rows.h"
#include "dependent_rows.h"
#include "optical.h"
extern int x2v_prr_cached_ae(uint32_t out[3]) __attribute__((weak));
static struct x2v_nr x2v_frame_nr;
static unsigned nr_seen,nr_active,nr_low,nr_noae,nr_min,nr_max,nr_fixes,nr_deps;
/* Read only metadata already owned for this callback. Record once at stop;
 * there are no per-frame syscalls, allocations or control channel queries. */
static unsigned nr_id_count,nr_first,nr_last,nr_breaks,nr_reversals;
static uint64_t nr_start_us,nr_end_us,nr_longest;
static void nr_clock(unsigned id,uint64_t stamp){
    if(nr_id_count++){
        if(id!=nr_last+1u)nr_breaks++;
        if(stamp<=nr_end_us)nr_reversals++;
        else if(stamp-nr_end_us>nr_longest)nr_longest=stamp-nr_end_us;
    }else{
        nr_first=id;
        nr_start_us=stamp;
    }
    nr_last=id;
    nr_end_us=stamp;
}
static void nr_reset(void){
    nr_id_count=nr_first=nr_last=nr_breaks=nr_reversals=0;
    nr_start_us=nr_end_us=nr_longest=0;
    nr_seen=nr_active=nr_low=nr_noae=nr_max=nr_fixes=nr_deps=0;nr_min=0xffffffffu;
}
static void nr_pick(float black){
    uint32_t ae[3]={0};
    unsigned iso=0;
    if(x2v_prr_cached_ae&&!x2v_prr_cached_ae(ae))iso=ae[0];
    x2v_frame_nr=x2v_nr_curve(iso,black);
    if(pre.g.x0!=16 || pre.g.y0!=32 || pre.g.width!=3888 || pre.g.height!=2912 ||
        pre.g.src_stride_px!=3968 || pre.g.dst_stride_px!=3968 || pre.g.src_rows!=2946 ||
        pre.class_first!=5 || pre.white!=64681.f)x2v_frame_nr.iso=0;
    if(iso){
        if(iso<nr_min)nr_min=iso;
        if(iso>nr_max)nr_max=iso;
    }
    nr_seen++;
    if(x2v_frame_nr.iso)nr_active++;
    else if(!iso)nr_noae++;
    else nr_low++;
}
static void nr_report(void){
    fprintf(stderr,"X2V_QUALITY clock samples=%u first=%u last=%u breaks=%u reversals=%u span=%llu longest=%llu\n",
       nr_id_count,nr_first,nr_last,nr_breaks,nr_reversals,
       (unsigned long long)(nr_end_us-nr_start_us),(unsigned long long)nr_longest);
    fprintf(stderr,"X2V_QUALITY v14 hf=still2 seen=%u active=%u bypass=%u missing=%u video_iso=%u:%u repaired=%u deps=%u\n",
       nr_seen,nr_active,nr_low,nr_noae,nr_max?nr_min:0,nr_max,nr_fixes,nr_deps);
}
#endif
