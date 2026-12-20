/* Decouple the filter selection from the file's actual capture metadata.
 * Keep factory video gain authoritative when high. For as-shot high ISO
 * with a confirmed low-gain preview, use a gentle band, NOT the full ISO.
 * No guessing from stale/missing AE. */
#ifndef X2V_NR_BAND_H
#define X2V_NR_BAND_H
static inline unsigned x2v_choose_nr_band(unsigned video,unsigned still){
    if(video<25 || video>409600)return 0;
    if(still<1600 || still>51200)return video;
    unsigned floor=still>=6400 ? 1600 : still/4;
    if(floor<800)floor=800;
    return video>floor?video:floor;
}
#endif
