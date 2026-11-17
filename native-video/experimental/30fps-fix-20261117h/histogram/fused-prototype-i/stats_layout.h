#ifndef X2V_HIST_PRIVATE_STATS_LAYOUT_H
#define X2V_HIST_PRIVATE_STATS_LAYOUT_H
/* Private TUs only: exact frozen structure, no embedded collector functions.
 * Public fused_hist.h forward-declares it and never suppresses original header. */
#ifndef X2V_TOOLS_RAW_STATS_H
struct tools_raw_stats {
 uint32_t bins[3][256],count[3],clipped[3],maximum[3];
 float black,white;uint32_t source_clip_code;int high_valid;
};
#endif
_Static_assert(sizeof(struct tools_raw_stats)==3124,"frozen stats ABI");
#endif
