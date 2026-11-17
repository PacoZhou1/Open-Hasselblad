#include "prr_pre.h"
#include "tools_raw_stats.h"
#include "fused_hist.h"
#include "stats_layout.h"
void x2v_hist_reference(struct tools_raw_stats*out,const uint16_t*raw,const struct prr_pre_geom*g,float white,int all){tools_raw_collect(out,raw,g,white,all);}
